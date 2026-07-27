import json
from app.database.models import AuditEvent


class SqlAuditLog:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def record(self, event_type: str, subject_id: str, details: dict, user_id=None, workspace_id=None, project_id=None) -> None:
        with self.session_factory() as session:
            session.add(AuditEvent(event_type=event_type, subject_id=subject_id, details_json=json.dumps(details, sort_keys=True), user_id=user_id, workspace_id=workspace_id, project_id=project_id))
            session.commit()

    def list(self) -> list[AuditEvent]:
        with self.session_factory() as session:
            return session.query(AuditEvent).order_by(AuditEvent.id).all()
