"""Secret-free persistence for Stage 8 YouTube pilot evidence."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from app.database.models import YouTubePilotEvidence


class YouTubePilotEvidenceRepository:
    def __init__(self, sessions):
        self.sessions = sessions

    def get_by_legacy_upload(self, legacy_upload_id: str):
        with self.sessions() as session:
            return session.query(YouTubePilotEvidence).filter_by(legacy_upload_id=legacy_upload_id).one_or_none()

    def import_legacy(self, *, workspace_id: str, social_account_id: str, legacy_upload_id: str,
                      youtube_video_id: str, uploaded_at: datetime, privacy_status: str,
                      channel_id: str):
        with self.sessions() as session:
            item = session.query(YouTubePilotEvidence).filter_by(legacy_upload_id=legacy_upload_id).one_or_none()
            if item is None:
                item = YouTubePilotEvidence(
                    id=str(uuid4()), workspace_id=workspace_id, social_account_id=social_account_id,
                    legacy_upload_id=legacy_upload_id, youtube_video_id=youtube_video_id,
                    uploaded_at=uploaded_at, privacy_status=privacy_status, channel_id=channel_id,
                )
                session.add(item)
            else:
                # Re-importing is idempotent and corrects only the same
                # non-secret historical fields from the authoritative legacy row.
                item.workspace_id = workspace_id
                item.social_account_id = social_account_id
                item.youtube_video_id = youtube_video_id
                item.uploaded_at = uploaded_at
                item.privacy_status = privacy_status
                item.channel_id = channel_id
            session.commit(); session.refresh(item)
            return item

    def update(self, legacy_upload_id: str, **states):
        allowed = {"authorization_state", "final_confirmation", "test_channel_approved",
                   "test_media_approved", "kill_switch_active", "credential_readiness",
                   "governance_readiness", "transport_readiness", "recovery_outcome", "safe_audit_code",
                   "approved_media_path", "one_file_only", "private_only", "scheduling_allowed",
                   "batch_allowed", "retry_after_ambiguous_allowed", "pilot_transport_configured",
                   "pilot_execution_state", "pilot_attempt_id", "pilot_video_id", "pilot_completed_at"}
        if set(states) - allowed:
            raise ValueError("Unsupported pilot evidence field.")
        with self.sessions() as session:
            item = session.query(YouTubePilotEvidence).filter_by(legacy_upload_id=legacy_upload_id).one_or_none()
            if item is None:
                raise ValueError("Pilot evidence was not found.")
            for name, value in states.items():
                setattr(item, name, value)
            item.updated_at = datetime.now(timezone.utc)
            session.commit(); session.refresh(item)
            return item
