"""Atomic, identity-scoped persistence for editable folder-video reviews."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from uuid import uuid4

from sqlalchemy import select

from app.application.video_vision_analysis import VideoVisionDraft
from app.database.models import FolderSourceFileRecord, FolderVideoReviewRecord


class FolderVideoReviewRepositoryError(ValueError):
    """Safe failure for unavailable or invalid persisted review data."""


@dataclass(frozen=True)
class StoredVideoReview:
    draft: VideoVisionDraft
    source_fingerprint: str
    approved: bool
    created_at: datetime
    updated_at: datetime
    approved_at: datetime | None = None


class FolderVideoReviewRepository:
    def __init__(self, sessions): self.sessions = sessions

    @staticmethod
    def _source(session, workspace_id, mapping_id, source_file_id):
        source = session.scalar(select(FolderSourceFileRecord).where(
            FolderSourceFileRecord.workspace_id == workspace_id,
            FolderSourceFileRecord.mapping_id == mapping_id,
            FolderSourceFileRecord.id == source_file_id,
        ))
        if source is None:
            raise FolderVideoReviewRepositoryError("The selected video review is unavailable.")
        return source

    @staticmethod
    def _decode(record, fingerprint):
        if record.source_fingerprint != fingerprint:
            return None
        try:
            tags = json.loads(record.tags_json); hashtags = json.loads(record.hashtags_json)
            draft = VideoVisionDraft.from_mapping({
                "summary": record.summary, "hook": record.hook, "title": record.title,
                "description": record.description, "tags": tags, "hashtags": hashtags,
                "edit_guidance": record.editing_guidance,
            })
        except Exception as error:
            raise FolderVideoReviewRepositoryError("The saved video review is invalid. Regenerate the local analysis.") from error
        return StoredVideoReview(draft, record.source_fingerprint, bool(record.approved), record.created_at, record.updated_at, record.approved_at)

    def get(self, workspace_id, mapping_id, source_file_id):
        with self.sessions() as session:
            source = self._source(session, workspace_id, mapping_id, source_file_id)
            record = session.scalar(select(FolderVideoReviewRecord).where(
                FolderVideoReviewRecord.workspace_id == workspace_id,
                FolderVideoReviewRecord.mapping_id == mapping_id,
                FolderVideoReviewRecord.source_file_id == source_file_id,
            ))
            return None if record is None else self._decode(record, source.source_fingerprint)

    def save_draft(self, workspace_id, mapping_id, source_file_id, draft):
        return self._save(workspace_id, mapping_id, source_file_id, draft, approved=False)

    def approve(self, workspace_id, mapping_id, source_file_id, draft):
        return self._save(workspace_id, mapping_id, source_file_id, draft, approved=True)

    def _save(self, workspace_id, mapping_id, source_file_id, draft, *, approved):
        # Validation occurs before entering the transaction; all field and approval changes commit together.
        draft = VideoVisionDraft.from_mapping({
            "summary": draft.summary, "hook": draft.hook, "title": draft.title,
            "description": draft.description, "tags": list(draft.tags),
            "hashtags": list(draft.hashtags), "edit_guidance": draft.edit_guidance,
        })
        now = datetime.now(timezone.utc)
        with self.sessions.begin() as session:
            source = self._source(session, workspace_id, mapping_id, source_file_id)
            record = session.scalar(select(FolderVideoReviewRecord).where(
                FolderVideoReviewRecord.workspace_id == workspace_id,
                FolderVideoReviewRecord.mapping_id == mapping_id,
                FolderVideoReviewRecord.source_file_id == source_file_id,
            ))
            if record is None:
                record = FolderVideoReviewRecord(id=uuid4().hex, workspace_id=workspace_id, mapping_id=mapping_id,
                    source_file_id=source_file_id, source_fingerprint=source.source_fingerprint, created_at=now, updated_at=now,
                    summary="", hook="", title="", description="", tags_json="[]", hashtags_json="[]", editing_guidance="")
                session.add(record)
            record.source_fingerprint = source.source_fingerprint
            record.summary, record.hook, record.title = draft.summary, draft.hook, draft.title
            record.description, record.editing_guidance = draft.description, draft.edit_guidance
            record.tags_json = json.dumps(list(draft.tags), ensure_ascii=True, separators=(",", ":"))
            record.hashtags_json = json.dumps(list(draft.hashtags), ensure_ascii=True, separators=(",", ":"))
            record.approved, record.approved_at, record.updated_at = approved, now if approved else None, now
            session.flush()
            return self._decode(record, source.source_fingerprint)
