"""Transactional persistence for validated, secret-free channel profiles."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import delete, select, update

from app.application.channel_profiles import ChannelProfile, ChannelProfiles
from app.database.models import ChannelProfileRecord


class CorruptChannelProfileError(ValueError):
    """A persisted row could not be safely decoded as a ChannelProfile."""


class ChannelProfileRepository:
    def __init__(self, sessions):
        self.sessions = sessions

    @staticmethod
    def _decode(record: ChannelProfileRecord) -> ChannelProfile:
        try:
            profile = ChannelProfile.from_json(record.profile_json)
        except (TypeError, ValueError) as error:
            raise CorruptChannelProfileError("Stored channel profile is invalid.") from error
        if profile.id != record.id or profile.name != record.name or profile.platform.value != record.platform:
            raise CorruptChannelProfileError("Stored channel profile fields are inconsistent.")
        return profile

    def create(self, workspace_id: str, profile: ChannelProfile) -> ChannelProfile:
        if not workspace_id.strip():
            raise ValueError("workspace_id is required")
        with self.sessions.begin() as session:
            if session.get(ChannelProfileRecord, profile.id) is not None:
                raise ValueError("A channel profile with this ID already exists.")
            session.add(ChannelProfileRecord(id=profile.id, workspace_id=workspace_id, name=profile.name,
                platform=profile.platform.value, profile_json=profile.to_json(), is_default=False,
                created_at=profile.created_at, updated_at=profile.updated_at))
        return profile

    save = create

    def get(self, workspace_id: str, profile_id: str) -> ChannelProfile | None:
        with self.sessions() as session:
            record = session.scalar(select(ChannelProfileRecord).where(
                ChannelProfileRecord.workspace_id == workspace_id, ChannelProfileRecord.id == profile_id))
            return None if record is None else self._decode(record)

    def list(self, workspace_id: str) -> tuple[ChannelProfile, ...]:
        with self.sessions() as session:
            records = session.scalars(select(ChannelProfileRecord).where(
                ChannelProfileRecord.workspace_id == workspace_id).order_by(
                ChannelProfileRecord.name.asc(), ChannelProfileRecord.id.asc())).all()
            return tuple(self._decode(record) for record in records)

    def update(self, workspace_id: str, profile: ChannelProfile) -> ChannelProfile:
        now = datetime.now(timezone.utc)
        revised = profile.model_copy(update={"updated_at": now})
        with self.sessions.begin() as session:
            record = session.scalar(select(ChannelProfileRecord).where(
                ChannelProfileRecord.workspace_id == workspace_id, ChannelProfileRecord.id == profile.id))
            if record is None:
                raise KeyError(profile.id)
            record.name, record.platform = revised.name, revised.platform.value
            record.profile_json, record.updated_at = revised.to_json(), revised.updated_at
        return revised

    def delete(self, workspace_id: str, profile_id: str) -> bool:
        with self.sessions.begin() as session:
            result = session.execute(delete(ChannelProfileRecord).where(
                ChannelProfileRecord.workspace_id == workspace_id, ChannelProfileRecord.id == profile_id))
            return bool(result.rowcount)

    def duplicate(self, workspace_id: str, profile_id: str, name: str | None = None) -> ChannelProfile:
        source = self.get(workspace_id, profile_id)
        if source is None:
            raise KeyError(profile_id)
        now = datetime.now(timezone.utc)
        payload = source.to_dict()
        payload.update({"id": str(uuid4()), "name": f"{source.name} copy" if name is None else name,
            "created_at": now, "updated_at": now})
        copy = ChannelProfile.from_dict(payload)
        return self.create(workspace_id, copy)

    def set_default(self, workspace_id: str, profile_id: str | None) -> ChannelProfile | None:
        with self.sessions.begin() as session:
            selected = None
            if profile_id is not None:
                selected = session.scalar(select(ChannelProfileRecord).where(
                    ChannelProfileRecord.workspace_id == workspace_id, ChannelProfileRecord.id == profile_id))
                if selected is None:
                    raise KeyError(profile_id)
            session.execute(update(ChannelProfileRecord).where(
                ChannelProfileRecord.workspace_id == workspace_id).values(is_default=False))
            if selected is not None:
                selected.is_default = True
                return self._decode(selected)
        return None

    def get_default(self, workspace_id: str) -> ChannelProfile | None:
        with self.sessions() as session:
            records = session.scalars(select(ChannelProfileRecord).where(
                ChannelProfileRecord.workspace_id == workspace_id,
                ChannelProfileRecord.is_default.is_(True)).order_by(ChannelProfileRecord.id.asc())).all()
            if len(records) > 1:
                raise CorruptChannelProfileError("Multiple default channel profiles are stored.")
            return None if not records else self._decode(records[0])

    def import_json(self, workspace_id: str, value: str) -> tuple[ChannelProfile, ...]:
        collection = ChannelProfiles.from_json(value)
        # Validate every item before any write occurs.
        with self.sessions.begin() as session:
            for profile in collection.profiles:
                if session.get(ChannelProfileRecord, profile.id) is not None:
                    raise ValueError("A channel profile with this ID already exists.")
                session.add(ChannelProfileRecord(id=profile.id, workspace_id=workspace_id, name=profile.name,
                    platform=profile.platform.value, profile_json=profile.to_json(), is_default=False,
                    created_at=profile.created_at, updated_at=profile.updated_at))
        return tuple(collection.profiles)
