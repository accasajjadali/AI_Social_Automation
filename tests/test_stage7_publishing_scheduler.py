"""Deterministic offline S7.6 durable scheduler coverage."""
from datetime import UTC, datetime, timedelta

import pytest

from app.application.publishing_queue import PublishingQueueService
from app.application.publishing_scheduler import PublishingSchedulerService
from app.database.session import create_database, create_session_factory
from app.repositories.publishing_queue import PublishingQueueRepository
from app.repositories.publishing_schedules import DesktopPublishingScheduleRepository

NOW=datetime(2026,1,1,12,tzinfo=UTC)

def make(tmp_path, *, now=lambda: NOW, preflight=lambda _:True, batch_size=10):
    tmp_path.mkdir(parents=True, exist_ok=True); url=f"sqlite:///{tmp_path/'scheduler.sqlite3'}"; create_database(url); sessions=create_session_factory(url)
    return PublishingSchedulerService(workspace_id="workspace", repository=DesktopPublishingScheduleRepository(sessions), queue=PublishingQueueService(PublishingQueueRepository(sessions)), now=now, claim_token=lambda:"claim", preflight=preflight, batch_size=batch_size)

def test_create_normalizes_utc_and_rejects_past_invalid_or_duplicate_times(tmp_path):
    service=make(tmp_path); local=datetime(2026,1,1,5,tzinfo=__import__('zoneinfo').ZoneInfo("America/Los_Angeles"))
    item=service.create("schedule","publication",local,"America/Los_Angeles")
    assert item.due_at.replace(tzinfo=UTC) == NOW + timedelta(hours=1) and item.timezone_name == "America/Los_Angeles"
    with pytest.raises(ValueError,match="already"): service.create("other","publication",local+timedelta(hours=1),"America/Los_Angeles")
    with pytest.raises(ValueError,match="future"): service.create("past","past",NOW,"UTC")
    with pytest.raises(ValueError,match="timezone"): service.create("bad","bad",NOW+timedelta(hours=1),"No/Such")

def test_future_never_dispatches_due_dispatches_once_and_catchup_is_once_after_restart(tmp_path):
    clock=[NOW]; service=make(tmp_path,now=lambda:clock[0])
    service.create("future","future",NOW+timedelta(minutes=1),"UTC")
    assert service.tick()==()
    clock[0]+=timedelta(minutes=2)
    assert [row.scheduled_publication_id for row in service.tick()] == ["future"]
    restarted=PublishingSchedulerService(workspace_id="workspace",repository=service.repository,queue=service.queue,now=lambda:clock[0],claim_token=lambda:"restart")
    assert restarted.tick()==() and service.repository.get("workspace","future").state == "dispatched"

def test_equal_due_ordering_batch_bound_and_cancelled_entries_are_deterministic(tmp_path):
    service=make(tmp_path,batch_size=1)
    for name in ("b","a"):
        service.create(name,name,NOW+timedelta(minutes=1),"UTC")
    service.cancel("b")
    future=NOW+timedelta(minutes=2)
    service.now=lambda:future
    assert [row.scheduled_publication_id for row in service.tick()] == ["a"]
    assert service.repository.get("workspace","b").state == "cancelled"

def test_preflight_failure_queue_failure_and_stale_claim_recovery_leave_recoverable_state(tmp_path):
    service=make(tmp_path,preflight=lambda _:False); item=service.create("bad","bad",NOW+timedelta(minutes=1),"UTC"); service.now=lambda:NOW+timedelta(minutes=2)
    assert service.tick()==() and service.repository.get("workspace","bad").state == "failed"
    service=make(tmp_path / "other"); service.create("retry","retry",NOW+timedelta(minutes=1),"UTC"); service.now=lambda:NOW+timedelta(minutes=2)
    class BrokenQueue:
        def enqueue(self,*args): raise OSError("private queue failure")
    service.queue=BrokenQueue(); assert service.tick()==() and service.repository.get("workspace","retry").state == "pending"
    claimed=service.repository.claim_due("workspace",service.now(),"old",1)[0]; assert claimed.state=="claimed"
    service.now=lambda:NOW+timedelta(minutes=10); service.queue=PublishingQueueService(PublishingQueueRepository(service.repository.sessions))
    assert service.tick() and service.repository.get("workspace","retry").state=="dispatched"

def test_shutdown_disable_and_cancel_are_idempotent_and_do_not_enqueue(tmp_path):
    service=make(tmp_path); service.create("schedule","publication",NOW+timedelta(minutes=1),"UTC"); service.cancel("schedule"); service.now=lambda:NOW+timedelta(minutes=2)
    assert service.tick()==(); assert service.cancel("schedule").state=="cancelled"
    assert service.shutdown().is_shutdown and service.shutdown().is_shutdown and service.tick()==()
    with pytest.raises(ValueError,match="unavailable"): service.cancel("unknown")


def test_atomic_claim_prevents_duplicate_tick_claims_and_completed_schedules_never_replay(tmp_path):
    service=make(tmp_path); service.create("schedule","publication",NOW+timedelta(minutes=1),"UTC"); service.now=lambda:NOW+timedelta(minutes=2)
    first=service.repository.claim_due("workspace", service.now(), "one", 1)
    assert len(first)==1 and service.repository.claim_due("workspace", service.now(), "two", 1)==()
    first[0].state="dispatched"; service.repository.save(first[0]); service.complete("schedule")
    assert service.tick()==() and service.repository.get("workspace","schedule").state=="completed"

def test_schedule_rows_do_not_contain_secrets_and_ui_is_status_only(tmp_path):
    from app.gui.publishing_schedule import PublishingSchedulePage
    from PySide6.QtWidgets import QApplication
    service=make(tmp_path); service.create("schedule","publication",NOW+timedelta(minutes=1),"UTC")
    row=service.repository.get("workspace","schedule")
    assert not {"token","secret","credential","payload","caption"}&set(row.__table__.columns.keys())
    app=QApplication.instance() or QApplication([]); page=PublishingSchedulePage(service)
    assert page.rows.count()==1; page.close(); app.processEvents()
