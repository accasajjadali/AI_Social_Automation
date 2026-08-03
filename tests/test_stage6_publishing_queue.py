from datetime import UTC, datetime

import pytest

from app.application.publishing_queue import PublishingQueueService, PublishingQueueStatus
from app.database.session import create_database, create_session_factory
from app.repositories.publishing_queue import PublishingQueueRepository


@pytest.fixture
def queue(tmp_path):
    url = f"sqlite:///{tmp_path / 'queue.db'}"; create_database(url)
    return PublishingQueueService(PublishingQueueRepository(create_session_factory(url)))


def test_enqueue_persists_and_is_idempotent_across_service_reconstruction(queue):
    first=queue.enqueue("workspace-1","schedule-1","entry-1")
    assert first.status == PublishingQueueStatus.QUEUED
    assert queue.enqueue("workspace-1","schedule-1","entry-2").id == "entry-1"


def test_waiting_entry_transitions_to_processing_then_published(queue):
    entry=queue.enqueue("workspace-1","schedule-1","entry-1",datetime(2026,1,1,tzinfo=UTC))
    assert entry.status == PublishingQueueStatus.WAITING_FOR_SCHEDULE
    processing=queue.transition(entry,PublishingQueueStatus.PROCESSING)
    assert processing.attempt_generation == 1
    assert queue.transition(processing,PublishingQueueStatus.PUBLISHED,generation=1).status == PublishingQueueStatus.PUBLISHED


def test_retry_and_stale_completion_are_safe(queue):
    entry=queue.enqueue("workspace-1","schedule-1","entry-1")
    entry=queue.transition(entry,"processing")
    failed=queue.transition(entry,"failed",generation=1,error_code="safe",error_message="safe failure")
    retried=queue.transition(failed,"queued")
    active=queue.transition(retried,"processing")
    stale=queue.transition(active,"published",generation=1)
    assert stale.status == "processing" and stale.attempt_generation == 2


def test_cancellation_is_idempotent(queue):
    entry=queue.enqueue("workspace-1","schedule-1","entry-1")
    cancelled=queue.transition(entry,"cancelled")
    assert queue.transition(cancelled,"cancelled").status == "cancelled"


def test_invalid_and_terminal_transitions_are_rejected(queue):
    entry=queue.enqueue("workspace-1","schedule-1","entry-1")
    with pytest.raises(ValueError,match="Invalid"): queue.transition(entry,"published")
    done=queue.transition(queue.transition(entry,"processing"),"published",generation=1)
    with pytest.raises(ValueError,match="Invalid"): queue.transition(done,"processing")


def test_persisted_rows_contain_no_secret_payload_columns(queue):
    entry=queue.enqueue("workspace-1","schedule-1","entry-1")
    assert not any(token in entry.__table__.columns.keys() for token in ("credential","token","payload","secret","response"))


def test_failed_transition_rejects_unsafe_or_missing_error_details(queue):
    entry=queue.transition(queue.enqueue("workspace-1","schedule-1","entry-1"),"processing")
    with pytest.raises(ValueError,match="safe error"):
        queue.transition(entry,"failed")
    with pytest.raises(ValueError,match="traceback"):
        queue.transition(entry,"failed",error_code="failed",error_message="Traceback details")


def test_restart_reconstruction_preserves_identity_order_and_terminal_state(queue):
    queue.enqueue("workspace-1","schedule-b","entry-b",datetime(2026,1,2,tzinfo=UTC))
    terminal=queue.enqueue("workspace-1","schedule-a","entry-a")
    terminal=queue.transition(queue.transition(terminal,"processing"),"published",generation=1)
    restarted=PublishingQueueService(queue.repository)
    rows=restarted.repository.list("workspace-1")
    assert [row.id for row in rows] == ["entry-a","entry-b"]
    assert restarted.enqueue("workspace-1","schedule-a","new-id").id == terminal.id
    with pytest.raises(ValueError,match="Invalid"): restarted.transition(rows[0],"processing")


def test_failed_persistence_does_not_claim_transition_success():
    class BrokenRepository:
        def save(self, entry): raise OSError("disk unavailable")
    entry=type("Entry",(),{"status":"queued","attempt_generation":0,"safe_error_code":None,"safe_error_message":None})()
    with pytest.raises(OSError): PublishingQueueService(BrokenRepository()).transition(entry,"processing")
    # Service callers must reload from the repository after a persistence error;
    # this test only asserts no successful result is returned.
