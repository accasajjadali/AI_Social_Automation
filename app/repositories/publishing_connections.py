"""Persistence for secret-free desktop publishing connection metadata."""
from __future__ import annotations

from datetime import datetime, timezone

from app.database.models import PublishingAccountConnection


class PublishingAccountConnectionRepository:
    """Stores references and safe lifecycle state, never credential material."""

    def __init__(self, sessions):
        self.sessions = sessions

    def get(self, workspace_id: str, account_id: str):
        with self.sessions() as session:
            return session.query(PublishingAccountConnection).filter_by(
                workspace_id=workspace_id, account_id=account_id
            ).one_or_none()

    def list(self, workspace_id: str):
        with self.sessions() as session:
            return tuple(session.query(PublishingAccountConnection).filter_by(
                workspace_id=workspace_id
            ).order_by(PublishingAccountConnection.account_id).all())

    def save(self, *, workspace_id: str, account_id: str, platform: str, credential_id: str,
             state: str, safe_error_code: str | None = None):
        with self.sessions() as session:
            item = session.query(PublishingAccountConnection).filter_by(
                workspace_id=workspace_id, account_id=account_id
            ).one_or_none()
            if item is None:
                item = PublishingAccountConnection(
                    workspace_id=workspace_id, account_id=account_id, platform=platform,
                    credential_id=credential_id, state=state, safe_error_code=safe_error_code,
                )
                session.add(item)
            else:
                item.platform = platform
                item.credential_id = credential_id
                item.state = state
                item.safe_error_code = safe_error_code
                item.updated_at = datetime.now(timezone.utc)
            session.commit()
            session.refresh(item)
            return item

    def remove(self, workspace_id: str, account_id: str) -> bool:
        with self.sessions() as session:
            item = session.query(PublishingAccountConnection).filter_by(
                workspace_id=workspace_id, account_id=account_id
            ).one_or_none()
            if item is None:
                return False
            session.delete(item)
            session.commit()
            return True
