"""Composition-owned, Qt-free presentation flow for Stage 6 publishing."""

from dataclasses import dataclass

from app.application.lifecycle import FriendlyErrorReporter
from app.application.publishing_queue import PublishingQueueStatus


@dataclass(frozen=True)
class PublishingQueueItemState:
    entry_id: str
    scheduled_publication_id: str
    status: str
    attempt_generation: int
    safe_error: str = ""
    can_publish: bool = False
    can_retry: bool = False
    can_cancel: bool = False
    external_publication_id: str = ""


@dataclass(frozen=True)
class PublishingPresentationState:
    accounts: tuple = ()
    draft: object | None = None
    queue_items: tuple[PublishingQueueItemState, ...] = ()
    preflight: object | None = None
    message: str = ""
    is_disposed: bool = False
    dispatch_status: str = "Remote publishing is disabled."


class PublishingIntegrationController:
    """Coordinates injected Stage 6 controllers; it owns no persistence or secrets."""

    def __init__(self, *, workspace_id, queue, orchestrator, accounts=None, composer=None, preflight=None, errors=None,
                 dispatch_state=None, pause_dispatch=None):
        if not isinstance(workspace_id, str) or not workspace_id.strip():
            raise ValueError("Publishing workspace identifier is required.")
        self.workspace_id = workspace_id
        self.queue = queue
        self.orchestrator = orchestrator
        self.accounts = accounts
        self.composer = composer
        self.preflight = preflight
        self.errors = errors or FriendlyErrorReporter()
        self.dispatch_state = dispatch_state
        self.pause_dispatch = pause_dispatch
        self._state = PublishingPresentationState()
        self._disposed = False

    @property
    def state(self):
        return self._state

    def refresh(self):
        if self._disposed:
            return self._state
        try:
            accounts = () if self.accounts is None else self.accounts.refresh().accounts
            draft = None if self.composer is None else self.composer.state.draft
            rows = tuple(self._to_item(entry) for entry in self.queue.repository.list(self.workspace_id))
            self._state = PublishingPresentationState(accounts, draft, rows, self._state.preflight, "", False, self._dispatch_status())
        except Exception as error:
            self._state = PublishingPresentationState(
                self._state.accounts,
                self._state.draft,
                self._state.queue_items,
                self._state.preflight,
                self._friendly("Could not refresh publishing queue"),
            )
        return self._state

    def pause_remote_dispatch(self):
        """A visible, idempotent local stop control; never starts dispatch."""
        if self._disposed or self.pause_dispatch is None:
            return self._failure("Could not pause remote publishing", "Publishing is unavailable.")
        try:
            self.pause_dispatch()
            state = self.refresh()
            self._state = PublishingPresentationState(
                state.accounts, state.draft, state.queue_items, state.preflight,
                "Remote publishing paused.", state.is_disposed, self._dispatch_status(),
            )
        except Exception:
            self._failure("Could not pause remote publishing", "Please try again.")
        return self._state

    def enqueue(self, scheduled_publication_id, entry_id, *, available_at=None):
        if self._disposed:
            return self._failure("Could not queue publication", "Publishing is unavailable.")
        try:
            self.queue.enqueue(self.workspace_id, scheduled_publication_id, entry_id, available_at)
            state = self.refresh()
            self._state = PublishingPresentationState(state.accounts, state.draft, state.queue_items, state.preflight, "Publication queued.")
        except Exception as error:
            self._failure("Could not queue publication", error)
        return self._state

    def preflight_and_enqueue(self, request, entry_id, *, available_at=None):
        if self._disposed or self.preflight is None:
            return self._failure("Could not queue publication", "Publishing is unavailable.")
        result = self.preflight.validate(request)
        if not result.is_ready:
            state = self.refresh()
            self._state = PublishingPresentationState(state.accounts, state.draft, state.queue_items, result, "Publication needs attention.")
            return self._state
        self.enqueue(request.publication_id, entry_id, available_at=available_at)
        self._state = PublishingPresentationState(
            self._state.accounts, self._state.draft, self._state.queue_items, result, self._state.message
        )
        return self._state

    def publish(self, entry_id):
        entry = self._entry(entry_id)
        if entry is None or self._disposed:
            return self._failure("Could not publish", "Queue item is unavailable.")
        try:
            self.orchestrator.dispatch(entry)
            return self.refresh()
        except Exception as error:
            return self._failure("Could not publish", error)

    def retry(self, entry_id):
        entry = self._entry(entry_id)
        if entry is None or self._disposed:
            return self._failure("Could not retry publication", "Queue item is unavailable.")
        try:
            self.orchestrator.retry(entry)
            return self.refresh()
        except Exception as error:
            return self._failure("Could not retry publication", error)

    def cancel(self, entry_id):
        entry = self._entry(entry_id)
        if entry is None or self._disposed:
            return self._failure("Could not cancel publication", "Queue item is unavailable.")
        try:
            status = PublishingQueueStatus(entry.status)
            if status in {PublishingQueueStatus.QUEUED, PublishingQueueStatus.WAITING_FOR_SCHEDULE}:
                self.queue.transition(entry, PublishingQueueStatus.CANCELLED)
            return self.refresh()
        except Exception as error:
            return self._failure("Could not cancel publication", error)

    def dispose(self):
        if self._disposed:
            return
        self._disposed = True
        self.orchestrator.shutdown()
        for controller in (self.accounts, self.composer):
            if controller is not None and hasattr(controller, "dispose"):
                controller.dispose()
        self._state = PublishingPresentationState(
            self._state.accounts, self._state.draft, self._state.queue_items, self._state.preflight, self._state.message, True
        )

    def _entry(self, entry_id):
        if not isinstance(entry_id, str) or not entry_id.strip():
            return None
        return self.queue.repository.get(self.workspace_id, entry_id)

    def _to_item(self, entry):
        status = PublishingQueueStatus(entry.status)
        retryable = getattr(entry, "safe_error_code", None) in {"submission_failed", "dispatch_failed"}
        return PublishingQueueItemState(
            entry.id,
            entry.scheduled_publication_id,
            status.value,
            entry.attempt_generation,
            getattr(entry, "safe_error_message", None) or "",
            self.orchestrator.can_dispatch(entry),
            status is PublishingQueueStatus.FAILED and retryable and not self._disposed,
            status in {PublishingQueueStatus.QUEUED, PublishingQueueStatus.WAITING_FOR_SCHEDULE} and not self._disposed,
            getattr(entry, "external_publication_id", None) or "",
        )

    def _failure(self, context, error):
        message = self._friendly(context)
        self._state = PublishingPresentationState(
            self._state.accounts, self._state.draft, self._state.queue_items, self._state.preflight, message, self._disposed
        )
        return self._state

    def _friendly(self, context):
        """Record one stable UI message without disclosing implementation details."""
        return self.errors.report(context, ValueError("Please review the publication and try again.")).message

    def _dispatch_status(self):
        if self.dispatch_state is None:
            return "Remote publishing is disabled."
        try:
            state = self.dispatch_state()
            return getattr(state, "message", "Remote publishing is disabled.")
        except Exception:
            return "Remote publishing is unavailable."
