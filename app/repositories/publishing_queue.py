"""Transactional persistence for strict Stage 6 publishing queue entries."""
from app.database.models import PublishingQueueEntry


class PublishingQueueRepository:
    def __init__(self, sessions): self.sessions = sessions
    def get(self, workspace_id, entry_id):
        with self.sessions() as session: return session.query(PublishingQueueEntry).filter_by(workspace_id=workspace_id, id=entry_id).one_or_none()
    def find_identity(self, workspace_id, scheduled_publication_id):
        with self.sessions() as session: return session.query(PublishingQueueEntry).filter_by(workspace_id=workspace_id, scheduled_publication_id=scheduled_publication_id).one_or_none()
    def create(self, entry):
        with self.sessions() as session:
            session.add(entry); session.commit(); session.refresh(entry); return entry
    def save(self, entry):
        with self.sessions() as session: session.merge(entry); session.commit(); return entry
    def list(self, workspace_id):
        with self.sessions() as session: return session.query(PublishingQueueEntry).filter_by(workspace_id=workspace_id).order_by(PublishingQueueEntry.available_at, PublishingQueueEntry.id).all()
