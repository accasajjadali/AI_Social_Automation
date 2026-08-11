"""Fail-closed Stage 8 governance around historical YouTube pilot evidence."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.application.release_governance import ReleaseGovernancePolicy
from app.security.publishing_credentials import CredentialAvailabilityProvider, CredentialReference


@dataclass(frozen=True)
class PilotReadiness:
    credential_readiness: str
    governance_readiness: str
    transport_readiness: str
    remote_publishing_active: bool = False


@dataclass(frozen=True)
class PilotPreflight:
    media_path: Path
    private_only: bool
    one_file_only: bool
    scheduling_allowed: bool
    batch_allowed: bool
    retry_after_ambiguous_allowed: bool
    credential_readiness: str
    governance_readiness: str
    transport_readiness: str
    ready_for_final_confirmation: bool


class YouTubePilotEvidenceService:
    """Records historical evidence and current readiness without dispatching work."""
    def __init__(self, repository, credentials: CredentialAvailabilityProvider, governance: ReleaseGovernancePolicy):
        self._repository, self._credentials, self._governance = repository, credentials, governance

    def import_legacy(self, *, workspace_id: str, social_account_id: str, legacy_upload_id: str,
                      youtube_video_id: str, uploaded_at: datetime, privacy_status: str, channel_id: str):
        if privacy_status != "private":
            raise ValueError("Legacy pilot evidence must be private.")
        return self._repository.import_legacy(
            workspace_id=workspace_id, social_account_id=social_account_id,
            legacy_upload_id=legacy_upload_id, youtube_video_id=youtube_video_id,
            uploaded_at=uploaded_at, privacy_status=privacy_status, channel_id=channel_id,
        )

    def record_authorization(self, legacy_upload_id: str, *, final_confirmation: bool,
                             test_channel_approved: bool, test_media_approved: bool,
                             kill_switch_active: bool, recovery_outcome: str = "not_required"):
        # A pilot starts fail-closed.  This method records intent, never enables transport.
        state = "authorized" if final_confirmation and test_channel_approved and test_media_approved else "pending"
        return self._repository.update(legacy_upload_id, authorization_state=state,
                                       final_confirmation=final_confirmation,
                                       test_channel_approved=test_channel_approved,
                                       test_media_approved=test_media_approved,
                                       kill_switch_active=kill_switch_active,
                                       recovery_outcome=recovery_outcome,
                                       safe_audit_code="pilot_authorization_recorded")

    def check_current_readiness(self, legacy_upload_id: str, *, credential: CredentialReference, governance_configuration,
                                transport_available: bool) -> PilotReadiness:
        credential_state = self._credentials.availability(credential).availability.value
        decision = self._governance.evaluate(governance_configuration)
        governance_state = "ready" if decision.may_configure_pilot else "pending"
        transport_state = "ready" if transport_available else "disabled"
        self._repository.update(legacy_upload_id, credential_readiness=credential_state,
                                governance_readiness=governance_state,
                                transport_readiness=transport_state,
                                safe_audit_code="current_readiness_checked")
        # S8.5 is evidence/readiness only: it never activates remote publishing.
        return PilotReadiness(credential_state, governance_state, transport_state, False)

    def prepare_private_pilot(self, legacy_upload_id: str, *, credential: CredentialReference,
                              media_path: str | Path, approved_channel_id: str,
                              governance_configuration, transport_configured: bool) -> PilotPreflight:
        """Persist local pilot approvals while deliberately withholding dispatch.

        This accepts exactly one local media path and writes fail-closed policy
        flags. It has no scheduler, queue, adapter submission, or network use.
        """
        path = Path(media_path) if isinstance(media_path, (str, Path)) else None
        if path is None or not path.is_file() or path.stat().st_size <= 0:
            raise ValueError("Approved pilot media must be a non-empty local file.")
        if path.suffix.casefold() not in {".mp4", ".mov", ".m4v"}:
            raise ValueError("Approved pilot media must be a supported video file.")
        item = self._repository.get_by_legacy_upload(legacy_upload_id)
        if item is None or item.channel_id != approved_channel_id:
            raise ValueError("Approved channel does not match pilot evidence.")
        credential_state = self._credentials.availability(credential).availability.value
        decision = self._governance.evaluate(governance_configuration)
        governance_state = "ready" if decision.may_configure_pilot else "pending_external_approval"
        transport_state = "configured_pilot_only" if transport_configured else "disabled"
        self._repository.update(
            legacy_upload_id, test_channel_approved=True, test_media_approved=True,
            approved_media_path=str(path), one_file_only=True, private_only=True,
            scheduling_allowed=False, batch_allowed=False, retry_after_ambiguous_allowed=False,
            pilot_transport_configured=bool(transport_configured), kill_switch_active=True,
            credential_readiness=credential_state, governance_readiness=governance_state,
            transport_readiness=transport_state, authorization_state="pending",
            final_confirmation=False, safe_audit_code="private_pilot_preflight_recorded",
        )
        # A kill switch remains active and confirmation remains false, so this
        # is never a dispatch-ready state.
        return PilotPreflight(path, True, True, False, False, False, credential_state,
                              governance_state, transport_state, False)
