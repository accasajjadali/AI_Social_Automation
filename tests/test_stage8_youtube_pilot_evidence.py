from datetime import datetime, timezone
import pytest

from app.application.release_governance import ReleaseGovernanceConfiguration, ReleaseGovernancePolicy
from app.application.youtube_pilot_evidence import YouTubePilotEvidenceService
from app.application.youtube_private_pilot import PrivateYouTubePilotService, PrivatePilotError
from app.database.session import create_database, create_session_factory
from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.repositories.youtube_pilot_evidence import YouTubePilotEvidenceRepository
from app.security.publishing_credentials import CredentialAvailability, CredentialAvailabilityResult, CredentialReference


class Credentials:
    def availability(self, reference):
        return CredentialAvailabilityResult(reference, CredentialAvailability.UNAVAILABLE)


class AvailableCredentials:
    def availability(self, reference):
        return CredentialAvailabilityResult(reference, CredentialAvailability.AVAILABLE)


def test_legacy_private_pilot_evidence_is_historical_secret_free_and_never_activates_remote_publishing(tmp_path):
    factory = create_session_factory(f"sqlite:///{tmp_path / 'pilot.db'}"); create_database(f"sqlite:///{tmp_path / 'pilot.db'}")
    repo = YouTubePilotEvidenceRepository(factory)
    service = YouTubePilotEvidenceService(repo, Credentials(), ReleaseGovernancePolicy())
    item = service.import_legacy(
        workspace_id="workspace", social_account_id="account", legacy_upload_id="718b908c-5485-4eb5-bef3-0d39dd3c5c28",
        youtube_video_id="f77BP53oc6A", uploaded_at=datetime(2026, 7, 28, 1, 40, 1, tzinfo=timezone.utc),
        privacy_status="private", channel_id="UCzGA7VsA5APEbbEp0kWcqJw",
    )
    assert item.channel_verification == item.privacy_verification == "historical"
    assert item.kill_switch_active and item.authorization_state == "pending"
    # An evidence import is safe to repeat during recovery; it never creates a
    # second pilot record or changes the legacy remote identity.
    repeated = service.import_legacy(
        workspace_id="workspace", social_account_id="account", legacy_upload_id=item.legacy_upload_id,
        youtube_video_id="f77BP53oc6A", uploaded_at=item.uploaded_at,
        privacy_status="private", channel_id="UCzGA7VsA5APEbbEp0kWcqJw",
    )
    assert repeated.id == item.id
    item = service.record_authorization(item.legacy_upload_id, final_confirmation=True,
        test_channel_approved=True, test_media_approved=True, kill_switch_active=True,
        recovery_outcome="ambiguous_outcome_recorded")
    reference = CredentialReference("credential", PublishingAccountReference("account", PublishingPlatform.YOUTUBE))
    readiness = service.check_current_readiness(item.legacy_upload_id, credential=reference,
        governance_configuration=ReleaseGovernanceConfiguration(), transport_available=False)
    stored = repo.get_by_legacy_upload(item.legacy_upload_id)
    assert readiness.remote_publishing_active is False
    assert stored.youtube_video_id == "f77BP53oc6A" and stored.privacy_status == "private"
    assert stored.credential_readiness == "unavailable" and stored.transport_readiness == "disabled"
    forbidden = {"token", "secret", "password", "credential", "access_token", "refresh_token"}
    assert not forbidden & set(stored.__table__.columns.keys())


def test_private_pilot_preflight_persists_one_file_private_no_schedule_no_batch_constraints(tmp_path):
    factory = create_session_factory(f"sqlite:///{tmp_path / 'pilot.db'}"); create_database(f"sqlite:///{tmp_path / 'pilot.db'}")
    repo = YouTubePilotEvidenceRepository(factory)
    service = YouTubePilotEvidenceService(repo, AvailableCredentials(), ReleaseGovernancePolicy())
    evidence = service.import_legacy(workspace_id="workspace", social_account_id="account", legacy_upload_id="legacy",
        youtube_video_id="video", uploaded_at=datetime(2026, 7, 28, tzinfo=timezone.utc), privacy_status="private", channel_id="channel")
    media = tmp_path / "pilot.mp4"; media.write_bytes(b"pilot")
    reference = CredentialReference("credential", PublishingAccountReference("account", PublishingPlatform.YOUTUBE))
    result = service.prepare_private_pilot(evidence.legacy_upload_id, credential=reference, media_path=media,
        approved_channel_id="channel", governance_configuration=ReleaseGovernanceConfiguration(), transport_configured=True)
    stored = repo.get_by_legacy_upload(evidence.legacy_upload_id)
    assert result.private_only and result.one_file_only and not result.scheduling_allowed and not result.batch_allowed
    assert not result.retry_after_ambiguous_allowed and not result.ready_for_final_confirmation
    assert stored.test_channel_approved and stored.test_media_approved and stored.private_only and stored.one_file_only
    assert not stored.scheduling_allowed and not stored.batch_allowed and not stored.retry_after_ambiguous_allowed
    assert stored.approved_media_path == str(media) and stored.transport_readiness == "configured_pilot_only"


def test_one_shot_private_pilot_refuses_a_second_submission_and_records_safe_completion(tmp_path):
    factory = create_session_factory(f"sqlite:///{tmp_path / 'pilot.db'}"); create_database(f"sqlite:///{tmp_path / 'pilot.db'}")
    repo = YouTubePilotEvidenceRepository(factory); credentials = AvailableCredentials()
    evidence_service = YouTubePilotEvidenceService(repo, credentials, ReleaseGovernancePolicy())
    evidence = evidence_service.import_legacy(workspace_id="workspace", social_account_id="account", legacy_upload_id="legacy",
        youtube_video_id="historic", uploaded_at=datetime(2026, 7, 28, tzinfo=timezone.utc), privacy_status="private", channel_id="channel")
    media = tmp_path / "pilot.mp4"; media.write_bytes(b"pilot")
    reference = CredentialReference("credential", PublishingAccountReference("account", PublishingPlatform.YOUTUBE))
    evidence_service.prepare_private_pilot(evidence.legacy_upload_id, credential=reference, media_path=media,
        approved_channel_id="channel", governance_configuration=ReleaseGovernanceConfiguration(), transport_configured=True)
    class CredentialsWithMaterial(AvailableCredentials):
        def retrieve(self, reference):
            from app.security.publishing_credentials import CredentialMaterial, CredentialRetrievalResult
            return CredentialRetrievalResult(reference, CredentialAvailability.AVAILABLE, CredentialMaterial("opaque"))
    class Session:
        def next_chunk(self): return __import__("app.platforms.youtube_adapter", fromlist=["YouTubeCompletion"]).YouTubeCompletion("pilot-video", "private")
    class Transport:
        def channel_id(self, _): return "channel"
        def begin_resumable(self, *_): return Session()
        def verify_private_video(self, *_): return True
    pilot = PrivateYouTubePilotService(repository=repo, credentials=CredentialsWithMaterial(), transport=Transport(), attempt_id=lambda: "one")
    pilot.record_final_authorization(evidence.legacy_upload_id)
    completed = pilot.execute_once(evidence.legacy_upload_id, credential=reference, title="Private pilot")
    assert completed.pilot_execution_state == "completed" and completed.pilot_video_id == "pilot-video"
    with pytest.raises(PrivatePilotError, match="already"):
        pilot.execute_once(evidence.legacy_upload_id, credential=reference, title="Private pilot")
    observed = pilot.observe_completed_recovery(evidence.legacy_upload_id)
    assert observed.recovery_outcome == "completed_no_retry_or_remote_cancellation"
