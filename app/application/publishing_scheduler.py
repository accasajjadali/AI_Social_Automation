"""Composition-owned deterministic local scheduler; it never runs a thread."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.database.models import DesktopPublishingSchedule

_TERMINAL={"dispatched", "completed", "cancelled", "failed"}

@dataclass(frozen=True)
class SchedulerState:
    is_enabled: bool = True
    is_shutdown: bool = False
    message: str = ""

class PublishingSchedulerService:
    """Stores one-time UTC schedule intent and dispatches durable queue intent."""
    def __init__(self, *, workspace_id, repository, queue, now, claim_token, batch_size=10, lease=timedelta(minutes=5), preflight=lambda _schedule: True):
        if not isinstance(batch_size, int) or isinstance(batch_size, bool) or batch_size <= 0: raise ValueError("Scheduler batch size must be positive.")
        self.workspace_id,self.repository,self.queue,self.now,self.claim_token,self.batch_size,self.lease,self.preflight=workspace_id,repository,queue,now,claim_token,batch_size,lease,preflight
        self.state=SchedulerState()
    def create(self, schedule_id, publication_id, local_due_at, timezone_name):
        if not isinstance(local_due_at, datetime) or local_due_at.tzinfo is None: raise ValueError("Scheduled time must be timezone-aware.")
        try: zone=ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError as error: raise ValueError("Scheduled timezone is invalid.") from error
        due=local_due_at.astimezone(timezone.utc)
        if due <= self.now(): raise ValueError("Scheduled time must be in the future.")
        if self.repository.find_identity(self.workspace_id, publication_id) is not None: raise ValueError("Publication is already scheduled.")
        return self.repository.create(DesktopPublishingSchedule(id=schedule_id, workspace_id=self.workspace_id, scheduled_publication_id=publication_id, due_at=due, timezone_name=zone.key, state="pending"))
    def cancel(self, schedule_id):
        item=self.repository.get(self.workspace_id,schedule_id)
        if item is None: raise ValueError("Scheduled publication is unavailable.")
        if item.state in {"completed", "dispatched"}: raise ValueError("Dispatched publications cannot be cancelled as a schedule.")
        if item.state == "cancelled": return item
        item.state="cancelled"; item.cancelled_at=self.now(); item.claim_token=None; return self.repository.save(item)
    def complete(self, schedule_id):
        item=self.repository.get(self.workspace_id,schedule_id)
        if item is None: raise ValueError("Scheduled publication is unavailable.")
        if item.state == "completed": return item
        if item.state != "dispatched": raise ValueError("Only dispatched schedules can be completed.")
        item.state="completed"; item.completed_at=self.now(); return self.repository.save(item)
    def tick(self):
        if self.state.is_shutdown or not self.state.is_enabled: return ()
        now=self.now(); self.repository.recover_stale_claims(self.workspace_id, now-self.lease)
        token=self.claim_token(); claimed=self.repository.claim_due(self.workspace_id, now, token, self.batch_size); dispatched=[]
        for item in claimed:
            try:
                if not self.preflight(item):
                    item.state="failed"; item.failed_at=now; item.safe_error_code="schedule_preflight_failed"; item.claim_token=None; self.repository.save(item); continue
                entry=self.queue.enqueue(self.workspace_id,item.scheduled_publication_id,f"schedule-{item.id}")
                item.state="dispatched"; item.dispatched_at=now; item.claim_token=None; self.repository.save(item); dispatched.append(entry)
            except Exception:
                item.state="pending"; item.claim_token=None; item.claimed_at=None; self.repository.save(item)
        return tuple(dispatched)
    def shutdown(self):
        if not self.state.is_shutdown: self.state=SchedulerState(self.state.is_enabled,True,"Scheduler stopped.")
        return self.state
    def set_enabled(self, value):
        if not isinstance(value,bool): raise ValueError("Scheduler enabled state must be boolean.")
        self.state=SchedulerState(value,self.state.is_shutdown,"" if value else "Scheduler is disabled."); return self.state
