"""Transactional persistence for the local Stage 7 desktop scheduler."""
from __future__ import annotations
from datetime import datetime, timezone
from sqlalchemy import and_
from app.database.models import DesktopPublishingSchedule


class DesktopPublishingScheduleRepository:
    def __init__(self, sessions): self.sessions = sessions
    def get(self, workspace_id, schedule_id):
        with self.sessions() as session: return session.query(DesktopPublishingSchedule).filter_by(workspace_id=workspace_id, id=schedule_id).one_or_none()
    def list(self, workspace_id):
        with self.sessions() as session: return tuple(session.query(DesktopPublishingSchedule).filter_by(workspace_id=workspace_id).order_by(DesktopPublishingSchedule.due_at, DesktopPublishingSchedule.id).all())
    def find_identity(self, workspace_id, publication_id):
        with self.sessions() as session: return session.query(DesktopPublishingSchedule).filter_by(workspace_id=workspace_id, scheduled_publication_id=publication_id).one_or_none()
    def create(self, item):
        with self.sessions() as session:
            session.add(item); session.commit(); session.refresh(item); return item
    def save(self, item):
        with self.sessions() as session: session.merge(item); session.commit(); return item
    def claim_due(self, workspace_id, now, token, limit):
        """Durably claim a deterministic bounded batch once."""
        with self.sessions() as session:
            candidates=session.query(DesktopPublishingSchedule.id).filter(and_(DesktopPublishingSchedule.workspace_id==workspace_id, DesktopPublishingSchedule.state=="pending", DesktopPublishingSchedule.due_at<=now)).order_by(DesktopPublishingSchedule.due_at, DesktopPublishingSchedule.id).limit(limit).all()
            claimed=[]
            for (schedule_id,) in candidates:
                updated=session.query(DesktopPublishingSchedule).filter_by(workspace_id=workspace_id,id=schedule_id,state="pending").update({"state":"claimed","claim_token":token,"claimed_at":now}, synchronize_session=False)
                if updated:
                    claimed.append(schedule_id)
            session.commit()
            return tuple(session.query(DesktopPublishingSchedule).filter(DesktopPublishingSchedule.id.in_(claimed)).order_by(DesktopPublishingSchedule.due_at,DesktopPublishingSchedule.id).all())
    def recover_stale_claims(self, workspace_id, before):
        with self.sessions() as session:
            rows=session.query(DesktopPublishingSchedule).filter(and_(DesktopPublishingSchedule.workspace_id==workspace_id, DesktopPublishingSchedule.state=="claimed", DesktopPublishingSchedule.claimed_at<before)).all()
            for row in rows: row.state="pending"; row.claim_token=None; row.claimed_at=None
            session.commit(); return len(rows)
