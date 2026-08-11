"""Bounded, deterministic, secret-free local diagnostics reporting."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
import json, platform, sys
from app.security.redaction import redact

MAX_DIAGNOSTICS_BYTES=65536

@dataclass(frozen=True)
class DiagnosticsReport:
    generated_at: str
    data: dict
    def to_json(self):
        value=json.dumps(self.data,sort_keys=True,separators=(",",":"))
        if len(value.encode())>MAX_DIAGNOSTICS_BYTES: raise ValueError("Diagnostics report exceeds the safe size limit.")
        return value

class DiagnosticsService:
    def __init__(self, *, sessions, workspace_id, now=lambda:datetime.now(timezone.utc), secret_store=None, adapter_states=()):
        self.sessions,self.workspace_id,self.now,self.secret_store,self.adapter_states=sessions,workspace_id,now,secret_store,tuple(adapter_states)
    def collect(self):
        from app.database.models import PublishingQueueEntry,DesktopPublishingSchedule,AuditEvent
        with self.sessions() as session:
            queue=session.query(PublishingQueueEntry.status).filter_by(workspace_id=self.workspace_id).all()
            schedules=session.query(DesktopPublishingSchedule.state).filter_by(workspace_id=self.workspace_id).all()
            events=session.query(AuditEvent).order_by(AuditEvent.id.desc()).limit(20).all()
        counts=lambda values: {key:sum(1 for value in values if value[0]==key) for key in sorted({value[0] for value in values})}
        failures=tuple(sorted({redact(event.event_type) for event in events if "fail" in event.event_type.casefold()}))
        data={"adapters":tuple(sorted(str(value) for value in self.adapter_states)),"application":"social-media-automation-platform","audit_failures":failures,"generated_at":self.now().astimezone(timezone.utc).isoformat(),"python":f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}","queue":counts(queue),"schedules":counts(schedules),"secret_store":"unavailable" if self.secret_store is None else "configured","system":platform.system(),"workspace":"configured" if self.workspace_id else "unavailable"}
        return DiagnosticsReport(data["generated_at"],data)
