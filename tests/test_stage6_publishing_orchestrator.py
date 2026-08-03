from datetime import UTC, datetime, timedelta

import pytest

from app.application.publishing_orchestrator import PublishingOrchestrator
from app.domain.publishing import (
    Caption,
    Hashtags,
    PostDraft,
    PublishingAccountReference,
    PublishingPlatform,
    SelectedMediaReference,
    SelectedPlatforms,
)
from app.platforms.publishing_adapters import FakePublishingPlatformAdapter
from app.security.publishing_credentials import (
    CredentialMaterial,
    CredentialReference,
    FakeCredentialProvider,
)


NOW = datetime(2026, 1, 1, tzinfo=UTC)


class Entry:
    def __init__(self, status, available_at=None):
        self.status = status
        self.available_at = available_at
        self.attempt_generation = 0
        self.scheduled_publication_id = "schedule"
        self.safe_error_code = None


class TransitionQueue:
    def __init__(self):
        self.calls = []

    def transition(self, entry, target, **kwargs):
        self.calls.append((entry, target, kwargs))
        generation = kwargs.get("generation")
        if generation is not None and generation != entry.attempt_generation:
            return entry
        if target == "processing":
            entry.attempt_generation += 1
        entry.status = target
        entry.safe_error_code = kwargs.get("error_code", entry.safe_error_code)
        return entry


def make_service(queue, **kwargs):
    return PublishingOrchestrator(
        queue,
        resolve_work=kwargs.get("resolve_work"),
        credentials=kwargs.get("credentials"),
        adapters=kwargs.get("adapters", {}),
        now=lambda: NOW,
        attempt_id=kwargs.get("attempt_id", lambda entry: f"attempt-{entry.attempt_generation}"),
        max_concurrency=kwargs.get("max_concurrency", 1),
    )


def test_due_work_acquires_once_and_future_or_terminal_work_is_skipped():
    queue = TransitionQueue()
    service = make_service(queue)
    due = Entry("queued")
    assert service.acquire(due) is due
    assert service.acquire(Entry("waiting_for_schedule", NOW + timedelta(seconds=1))) is None
    assert service.acquire(Entry("published")) is None
    assert len(queue.calls) == 1


def test_shutdown_prevents_new_acquisition_idempotently():
    queue = TransitionQueue()
    service = make_service(queue)
    service.shutdown()
    service.shutdown()
    assert service.acquire(Entry("queued")) is None and queue.calls == []


def test_fake_dispatch_validates_before_one_submission_and_releases_slot():
    account = PublishingAccountReference("account", PublishingPlatform.YOUTUBE)
    ref = CredentialReference("credential", account)
    creds = FakeCredentialProvider()
    creds.store(ref, CredentialMaterial("opaque"))
    draft = PostDraft(
        SelectedMediaReference("media", "video.mp4"),
        Caption(),
        Hashtags(),
        SelectedPlatforms((PublishingPlatform.YOUTUBE,)),
    )
    adapter = FakePublishingPlatformAdapter(PublishingPlatform.YOUTUBE)
    service = make_service(
        TransitionQueue(),
        resolve_work=lambda _: (account, ref, draft),
        credentials=creds,
        adapters={PublishingPlatform.YOUTUBE: adapter},
    )
    assert service.dispatch(Entry("queued")).status == "published"
    assert adapter.submitted_attempt_ids == ("attempt-1",)
    assert service.active_count == 0


def test_cancelled_work_never_resolves_credentials_or_submits():
    class UnexpectedCredentials:
        def retrieve(self, reference):
            raise AssertionError("cancelled work must not resolve credentials")

    service = make_service(
        TransitionQueue(),
        resolve_work=lambda _: (_ for _ in ()).throw(AssertionError("cancelled work must not resolve work")),
        credentials=UnexpectedCredentials(),
    )
    assert service.dispatch(Entry("cancelled")) is None


def test_missing_credential_fails_safely_and_releases_slot_before_submission():
    account = PublishingAccountReference("account", PublishingPlatform.YOUTUBE)
    ref = CredentialReference("credential", account)
    draft = PostDraft(
        SelectedMediaReference("media", "video.mp4"),
        Caption(),
        Hashtags(),
        SelectedPlatforms((PublishingPlatform.YOUTUBE,)),
    )
    adapter = FakePublishingPlatformAdapter(PublishingPlatform.YOUTUBE)
    service = make_service(
        TransitionQueue(),
        resolve_work=lambda _: (account, ref, draft),
        credentials=FakeCredentialProvider(),
        adapters={PublishingPlatform.YOUTUBE: adapter},
    )
    result = service.dispatch(Entry("queued"))
    assert result.status == "failed"
    assert result.safe_error_code == "credential_missing"
    assert adapter.submitted_attempt_ids == ()
    assert service.active_count == 0


def test_stale_wrong_attempt_and_duplicate_callbacks_do_not_mutate_or_release_twice():
    queue = TransitionQueue()
    entry = Entry("processing")
    entry.attempt_generation = 2
    service = make_service(queue)
    service._active = 1
    assert service.complete(entry, 1, success=True).status == "processing"
    assert service.active_count == 1
    assert service.complete(entry, 2, success=True).status == "published"
    assert service.active_count == 0
    assert service.complete(entry, 2, success=True).status == "published"
    assert service.active_count == 0


def test_failure_callback_records_safe_terminal_failure_and_releases_slot():
    entry = Entry("processing")
    entry.attempt_generation = 1
    service = make_service(TransitionQueue())
    service._active = 1
    result = service.complete(entry, 1, success=False)
    assert result.status == "failed"
    assert result.safe_error_code == "submission_failed"
    assert service.active_count == 0


def test_retry_only_requeues_retryable_failed_work_once():
    entry = Entry("failed")
    entry.safe_error_code = "submission_failed"
    service = make_service(TransitionQueue())
    assert service.retry(entry).status == "queued"
    assert service.retry(entry).status == "queued"


def test_retry_rejects_non_retryable_and_non_failed_work():
    service = make_service(TransitionQueue())
    rejected = Entry("failed")
    rejected.safe_error_code = "credential_missing"
    queued = Entry("queued")
    assert service.retry(rejected) is rejected
    assert service.retry(queued) is queued


def test_bounded_concurrency_releases_exactly_one_slot_per_terminal_attempt():
    queue = TransitionQueue()
    service = make_service(queue, max_concurrency=1)
    first, second = Entry("queued"), Entry("queued")
    assert service.acquire(first) is first
    assert service.active_count == 1
    assert service.acquire(second) is None
    service.complete(first, 1, success=True)
    assert service.active_count == 0
    assert service.acquire(second) is second
    assert service.active_count == 1


def test_shutdown_and_restart_leave_processing_work_non_dispatchable_and_recoverable():
    queue = TransitionQueue()
    entry = Entry("queued")
    running = make_service(queue)
    assert running.acquire(entry) is entry
    running.shutdown()
    assert running.complete(entry, 1, success=True) is entry
    restarted = make_service(queue)
    assert restarted.active_count == 0
    assert restarted.acquire(entry) is None
    assert entry.status == "processing"


def test_transition_failure_does_not_leak_an_in_memory_slot():
    class FailingQueue:
        def transition(self, entry, target, **kwargs):
            raise RuntimeError("persistence failed")

    service = make_service(FailingQueue())
    with pytest.raises(RuntimeError):
        service.acquire(Entry("queued"))
    assert service.active_count == 0


def test_max_concurrency_requires_positive_integer():
    with pytest.raises(ValueError):
        make_service(TransitionQueue(), max_concurrency=0)
