from datetime import UTC, datetime

import pytest

from app.application.youtube_adapter_integration import YouTubeIntegrationError, YouTubeOfflineIntegration
from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.security.publishing_credentials import CredentialReference, FakeCredentialProvider


def _account():
    return PublishingAccountReference("youtube-account", PublishingPlatform.YOUTUBE)


def test_offline_youtube_status_and_native_schedule_intent_are_explicitly_fail_closed():
    status = YouTubeOfflineIntegration.status(_account(), "channel-id", credential_ready=True, transport_ready=True, governance_ready=True)
    intent = YouTubeOfflineIntegration.native_schedule(_account(), "channel-id", "private", datetime(2026, 8, 12, 9, tzinfo=UTC))

    assert status.configured and not status.dispatch_enabled
    assert "disabled" in status.message.casefold()
    assert intent.status == "approval_required" and not intent.dispatch_enabled


def test_disabled_adapter_never_retrieves_credential_or_calls_transport(tmp_path):
    class Credentials(FakeCredentialProvider):
        def retrieve(self, reference):
            raise AssertionError("offline adapter must not retrieve credentials")

    adapter = YouTubeOfflineIntegration.disabled_adapter(
        credentials=Credentials(), credential_reference=lambda account: CredentialReference("ref", account),
        configuration=lambda request: None,
    )
    assert not adapter.validate_account(_account()).is_valid


def test_native_schedule_rejects_wrong_platform_and_naive_time():
    facebook = PublishingAccountReference("facebook", PublishingPlatform.FACEBOOK)
    with pytest.raises(YouTubeIntegrationError):
        YouTubeOfflineIntegration.native_schedule(facebook, "channel", "private", datetime.now())
    with pytest.raises(YouTubeIntegrationError):
        YouTubeOfflineIntegration.native_schedule(_account(), "channel", "private", datetime(2026, 8, 12, 9))
