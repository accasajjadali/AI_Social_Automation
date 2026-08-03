"""One-shot, explicitly authorized private YouTube pilot execution."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.platforms.youtube_adapter import YouTubeCompletion, YouTubeTransportRequest


class PrivatePilotError(ValueError):
    """A safe pilot lifecycle error; no provider response is retained."""


class PrivateYouTubePilotService:
    """Executes at most one approved private pilot; it is not a queue worker."""
    def __init__(self, *, repository, credentials, transport, now=None, attempt_id=None):
        self.repository, self.credentials, self.transport = repository, credentials, transport
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.attempt_id = attempt_id or (lambda: "private-pilot-once")

    def record_final_authorization(self, legacy_upload_id: str):
        item = self.repository.get_by_legacy_upload(legacy_upload_id)
        if item is None:
            raise PrivatePilotError("Pilot evidence is unavailable.")
        if not (item.test_channel_approved and item.test_media_approved and item.private_only and item.one_file_only):
            raise PrivatePilotError("Pilot approvals are incomplete.")
        return self.repository.update(legacy_upload_id, authorization_state="authorized", final_confirmation=True,
                                      governance_readiness="approved_for_one_pilot",
                                      safe_audit_code="private_pilot_final_authorization_recorded")

    def execute_once(self, legacy_upload_id: str, *, credential, title: str, description: str = ""):
        item = self.repository.get_by_legacy_upload(legacy_upload_id)
        if item is None:
            raise PrivatePilotError("Pilot evidence is unavailable.")
        if item.pilot_execution_state != "not_started":
            raise PrivatePilotError("This private pilot has already been submitted.")
        if not (item.authorization_state == "authorized" and item.final_confirmation and item.test_channel_approved and item.test_media_approved and item.private_only and item.one_file_only and not item.scheduling_allowed and not item.batch_allowed and not item.retry_after_ambiguous_allowed and item.kill_switch_active and item.pilot_transport_configured):
            raise PrivatePilotError("Private pilot safety gates are incomplete.")
        path = Path(item.approved_media_path or "")
        if not path.is_file() or path.stat().st_size <= 0:
            raise PrivatePilotError("Approved pilot media is unavailable.")
        retrieval = self.credentials.retrieve(credential)
        if getattr(retrieval, "material", None) is None:
            raise PrivatePilotError("Pilot credential is unavailable.")
        attempt = self.attempt_id()
        self.repository.update(legacy_upload_id, pilot_execution_state="submitting", pilot_attempt_id=attempt,
                               safe_audit_code="private_pilot_submission_started")
        try:
            actual_channel = self.transport.channel_id(retrieval.material)
            if actual_channel != item.channel_id:
                raise PrivatePilotError("The authenticated channel does not match the approved pilot channel.")
            session = self.transport.begin_resumable(YouTubeTransportRequest(path, title, description, "private", attempt), retrieval.material)
            while True:
                event = session.next_chunk()
                if isinstance(event, YouTubeCompletion):
                    if event.privacy != "private":
                        raise PrivatePilotError("The pilot response did not confirm private visibility.")
                    verifier = getattr(self.transport, "verify_private_video", None)
                    if not callable(verifier) or not verifier(event.video_id, item.channel_id, retrieval.material):
                        raise PrivatePilotError("The private pilot result could not be verified.")
                    return self.repository.update(legacy_upload_id, pilot_execution_state="completed",
                                                  pilot_video_id=event.video_id, pilot_completed_at=self.now(),
                                                  recovery_outcome="completed_no_retry_or_second_submission",
                                                  safe_audit_code="private_pilot_verified")
        except PrivatePilotError:
            self.repository.update(legacy_upload_id, pilot_execution_state="ambiguous",
                                   recovery_outcome="ambiguous_no_automatic_retry",
                                   safe_audit_code="private_pilot_requires_manual_recovery")
            raise
        except Exception:
            self.repository.update(legacy_upload_id, pilot_execution_state="ambiguous",
                                   recovery_outcome="ambiguous_no_automatic_retry",
                                   safe_audit_code="private_pilot_requires_manual_recovery")
            raise PrivatePilotError("Private pilot did not complete safely. Automatic retry is disabled.") from None

    def observe_completed_recovery(self, legacy_upload_id: str):
        """Record that a published pilot is neither retried nor remotely deleted."""
        item = self.repository.get_by_legacy_upload(legacy_upload_id)
        if item is None or item.pilot_execution_state != "completed":
            raise PrivatePilotError("Completed pilot evidence is unavailable.")
        return self.repository.update(legacy_upload_id,
                                      recovery_outcome="completed_no_retry_or_remote_cancellation",
                                      safe_audit_code="private_pilot_completion_recovery_observed")
