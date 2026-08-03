"""Qt-free orchestration boundary for injected fake publishing adapters."""

from app.application.publishing_queue import PublishingQueueStatus


class PublishingOrchestrator:
    """Acquires bounded queue work and delegates only to injected safe boundaries."""

    def __init__(
        self,
        queue,
        *,
        resolve_work,
        credentials,
        adapters,
        now,
        attempt_id,
        max_concurrency=1,
        allow_dispatch=True,
    ):
        if isinstance(max_concurrency, bool) or not isinstance(max_concurrency, int) or max_concurrency <= 0:
            raise ValueError("max_concurrency must be a positive integer")
        if not isinstance(allow_dispatch, bool):
            raise ValueError("allow_dispatch must be boolean")
        self.queue = queue
        self.resolve_work = resolve_work
        self.credentials = credentials
        self.adapters = dict(adapters)
        self.now = now
        self.attempt_id = attempt_id
        self.max_concurrency = max_concurrency
        self.allow_dispatch = allow_dispatch
        self._shutdown = False
        self._active = 0

    def shutdown(self):
        """Prevent new work; in-flight rows remain recoverable by the queue."""
        self._shutdown = True

    @property
    def is_shutdown(self):
        return self._shutdown

    @property
    def active_count(self):
        return self._active

    @staticmethod
    def _status(entry):
        return PublishingQueueStatus(entry.status)

    def can_dispatch(self, entry):
        return (
            self.allow_dispatch
            and not self._shutdown
            and self._active < self.max_concurrency
            and self._status(entry) in {
                PublishingQueueStatus.QUEUED,
                PublishingQueueStatus.WAITING_FOR_SCHEDULE,
            }
            and (entry.available_at is None or entry.available_at <= self.now())
        )

    def acquire(self, entry):
        """Acquire once through the existing queue transition service."""
        if not self.can_dispatch(entry):
            return None
        generation = entry.attempt_generation
        acquired = self.queue.transition(entry, PublishingQueueStatus.PROCESSING)
        if (
            self._status(acquired) is PublishingQueueStatus.PROCESSING
            and acquired.attempt_generation > generation
        ):
            self._active += 1
            return acquired
        return None

    def _release_if_terminal(self, result):
        if self._status(result) in {
            PublishingQueueStatus.PUBLISHED,
            PublishingQueueStatus.FAILED,
            PublishingQueueStatus.CANCELLED,
        }:
            self._active = max(0, self._active - 1)
        return result

    def _finish(self, entry, target, *, generation, **kwargs):
        result = self.queue.transition(entry, target, generation=generation, **kwargs)
        return self._release_if_terminal(result)

    def dispatch(self, entry):
        """Resolve and submit only through injected fake-safe boundaries."""
        entry = self.acquire(entry)
        if entry is None:
            return None
        try:
            account, credential_reference, draft = self.resolve_work(entry.scheduled_publication_id)
            adapter = self.adapters[account.platform]
            if not adapter.validate_account(account).is_valid:
                return self._finish(
                    entry,
                    PublishingQueueStatus.FAILED,
                    generation=entry.attempt_generation,
                    error_code="account_invalid",
                    error_message="Account validation failed.",
                )
            from app.domain.publishing import PublicationAttempt
            from app.platforms.publishing_adapters import PublicationSubmissionRequest

            attempt = PublicationAttempt(
                self.attempt_id(entry),
                entry.scheduled_publication_id,
                account.platform,
                entry.attempt_generation,
                self.now(),
            )
            request = PublicationSubmissionRequest(attempt, account, draft)
            validation = adapter.validate_submission(request)
            if not validation.is_valid:
                return self._finish(
                    entry,
                    PublishingQueueStatus.FAILED,
                    generation=entry.attempt_generation,
                    error_code=validation.error_code,
                    error_message=validation.error_message,
                )
            if hasattr(adapter, "submit_from_reference"):
                receipt = adapter.submit_from_reference(request, credential_reference)
            else:
                credential = self.credentials.retrieve(credential_reference)
                if getattr(credential, "material", None) is None:
                    return self._finish(
                        entry,
                        PublishingQueueStatus.FAILED,
                        generation=entry.attempt_generation,
                        error_code="credential_missing",
                        error_message="Credential is unavailable.",
                    )
                receipt = adapter.submit(request, credential.material)
            result = adapter.query_result(receipt)
            if result is not None and getattr(result, "status", None).value == "failed":
                return self._finish(entry, PublishingQueueStatus.FAILED, generation=entry.attempt_generation,
                                    error_code=result.error_code or "youtube_failed", error_message=result.error_message or "Publication failed safely.")
            return self._finish(
                entry,
                PublishingQueueStatus.PUBLISHED,
                generation=entry.attempt_generation,
                external_publication_id=getattr(result, "external_publication_id", None),
            )
        except Exception as error:
            code = getattr(error, "code", "dispatch_failed")
            message = "YouTube publication failed safely." if hasattr(error, "code") else "Mock dispatch failed safely."
            return self._finish(
                entry,
                PublishingQueueStatus.FAILED,
                generation=entry.attempt_generation,
                error_code=code,
                error_message=message,
            )

    def complete(self, entry, generation, *, success):
        """Apply one matching terminal callback; stale callbacks are no-ops."""
        if self._shutdown or self._status(entry) is not PublishingQueueStatus.PROCESSING:
            return entry
        target = PublishingQueueStatus.PUBLISHED if success else PublishingQueueStatus.FAILED
        kwargs = (
            {}
            if success
            else {
                "error_code": "submission_failed",
                "error_message": "Mock publication failed safely.",
            }
        )
        return self._finish(entry, target, generation=generation, **kwargs)

    def retry(self, entry):
        """Return eligible failed work to the existing queue exactly once."""
        if self._shutdown or self._status(entry) is not PublishingQueueStatus.FAILED:
            return entry
        if getattr(entry, "safe_error_code", None) not in {"submission_failed", "dispatch_failed"}:
            return entry
        return self.queue.transition(entry, PublishingQueueStatus.QUEUED)
