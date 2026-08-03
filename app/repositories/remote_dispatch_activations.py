"""Persistence for secret-free, bounded remote-dispatch activation state."""
from __future__ import annotations
from datetime import datetime, timezone
from app.database.models import RemoteDispatchActivation


class RemoteDispatchActivationRepository:
    def __init__(self, sessions): self.sessions = sessions
    def get(self, workspace_id, platform, account_id):
        with self.sessions() as s: return s.query(RemoteDispatchActivation).filter_by(workspace_id=workspace_id, platform=platform, account_id=account_id).one_or_none()
    def list(self, workspace_id):
        with self.sessions() as s: return tuple(s.query(RemoteDispatchActivation).filter_by(workspace_id=workspace_id).order_by(RemoteDispatchActivation.platform, RemoteDispatchActivation.account_id).all())
    def save(self, item):
        with self.sessions() as s:
            persisted = s.merge(item); s.commit(); s.refresh(persisted); return persisted
