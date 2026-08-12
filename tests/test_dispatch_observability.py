from datetime import UTC, datetime

import pytest

from app.application.dispatch_observability import (
    DispatchIdentity,
    DispatchObservabilityService,
    DispatchState,
    JsonDispatchJournal,
)
from app.domain.publishing import PublishingPlatform


def _identity(attempt: str = "attempt-1", *, mapping: str = "mapping-a") -> DispatchIdentity:
    return DispatchIdentity(
        source_fingerprint="source-sha256",
        mapping_id=mapping,
        derivative_hash="derived-sha256",
        account_id="account-a",
        destination_identity="channel-a",
        platform=PublishingPlatform.YOUTUBE,
        remote_attempt_identity=attempt,
    )


def _service(tmp_path):
    return DispatchObservabilityService(
        JsonDispatchJournal(tmp_path / "dispatch-journal.json"),
        clock=lambda: datetime(2026, 8, 12, 12, 0, tzinfo=UTC),
    )


def test_exact_duplicate_and_restart_reuse_one_attempt(tmp_path):
    service = _service(tmp_path)
    first = service.begin(_identity())
    assert service.begin(_identity()).id == first.id

    restarted = _service(tmp_path)
    assert restarted.begin(_identity()).id == first.id
    assert len(restarted.records()) == 1
    assert restarted.records()[0].state is DispatchState.QUEUED


def test_output_duplicate_with_new_remote_identity_is_blocked_while_active(tmp_path):
    service = _service(tmp_path)
    original = service.begin(_identity())
    service.mark_submitting(original.id)

    duplicate = service.begin(_identity("attempt-2"))

    assert duplicate.state is DispatchState.DUPLICATE_BLOCKED
    assert not service.retry_decision(duplicate.id).allowed
    assert len(service.records()) == 2


def test_published_result_is_durable_sanitized_and_never_retried(tmp_path):
    service = _service(tmp_path)
    record = service.begin(_identity())
    service.mark_submitting(record.id)
    completed = service.mark_published(
        record.id,
        remote_id="youtube-video-123",
        remote_url="https://www.youtube.com/watch?v=youtube-video-123",
    )

    restarted = _service(tmp_path)
    restored = next(item for item in restarted.records() if item.id == completed.id)
    assert restored.state is DispatchState.PUBLISHED
    assert restored.latest.remote_id == "youtube-video-123"
    assert not restarted.retry_decision(restored.id).allowed
    with pytest.raises(ValueError):
        service.mark_published(record.id, remote_id="bad identifier")


def test_ambiguous_state_blocks_automatic_retry_and_explains_inspection(tmp_path):
    service = _service(tmp_path)
    record = service.begin(_identity())
    service.mark_submitting(record.id)
    ambiguous = service.mark_ambiguous(record.id)

    decision = service.retry_decision(ambiguous.id)
    duplicate = service.begin(_identity("attempt-2"))

    assert not decision.allowed
    assert "exact destination account" in decision.message
    assert duplicate.state is DispatchState.DUPLICATE_BLOCKED


def test_failed_attempt_allows_only_a_new_explicit_attempt_identity(tmp_path):
    service = _service(tmp_path)
    first = service.begin(_identity())
    service.mark_submitting(first.id)
    failed = service.mark_failed(first.id, "rate_limit")

    assert service.retry_decision(failed.id).allowed
    assert service.begin(_identity()).id == first.id
    retry = service.begin(_identity("attempt-2"))
    assert retry.id != first.id
    assert retry.state is DispatchState.QUEUED


def test_late_and_mismatched_callbacks_are_idempotent_or_ambiguous(tmp_path):
    service = _service(tmp_path)
    record = service.begin(_identity())
    submitting = service.mark_submitting(record.id)

    ambiguous = service.apply_callback(
        submitting.id,
        remote_attempt_identity="different-attempt",
        state=DispatchState.PUBLISHED,
        remote_id="remote-1",
    )
    assert ambiguous.state is DispatchState.AMBIGUOUS
    assert len(ambiguous.transitions) == 3

    unchanged = service.apply_callback(
        ambiguous.id,
        remote_attempt_identity="attempt-1",
        state=DispatchState.PUBLISHED,
        remote_id="late-remote",
    )
    assert unchanged == ambiguous


def test_journal_rejects_history_rewrite_and_corruption_fails_closed(tmp_path):
    path = tmp_path / "dispatch-journal.json"
    service = _service(tmp_path)
    record = service.begin(_identity())
    submitting = service.mark_submitting(record.id)

    with pytest.raises(ValueError):
        JsonDispatchJournal(path).save(record)
    assert service.records()[0] == submitting

    path.write_text("{not valid json", encoding="utf-8")
    assert JsonDispatchJournal(path).list() == ()
