from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.application.tiktok_adapter_integration import (
    TikTokCreatorCapabilities,
    TikTokIntegrationError,
    TikTokOfflineIntegration,
    TikTokPrivacyLevel,
    TikTokPublicationIntent,
)
from app.domain.publishing import PublishingAccountReference, PublishingPlatform


def _creator(**changes):
    values = {
        "account_id": "account-a",
        "creator_id": "creator-a",
        "privacy_level_options": (
            TikTokPrivacyLevel.SELF_ONLY,
            TikTokPrivacyLevel.PUBLIC_TO_EVERYONE,
        ),
        "comments_available": True,
        "duet_available": False,
        "stitch_available": True,
        "maximum_video_duration_seconds": 180,
    }
    values.update(changes)
    return TikTokCreatorCapabilities(**values)


def _intent(**changes):
    values = {
        "account": PublishingAccountReference(
            "account-a", PublishingPlatform.TIKTOK
        ),
        "creator": _creator(),
        "media_path": Path("approved.mp4"),
        "duration_seconds": 60,
        "title": "Editable title #tag",
        "privacy_level": TikTokPrivacyLevel.SELF_ONLY,
        "allow_comments": False,
        "allow_duet": False,
        "allow_stitch": False,
        "music_usage_confirmed": True,
        "user_confirmed": True,
    }
    values.update(changes)
    return TikTokPublicationIntent(**values)


def test_tiktok_status_is_capability_declared_and_fail_closed():
    status = TikTokOfflineIntegration().status(
        _creator(),
        video_publish_scope_ready=True,
        video_upload_scope_ready=True,
        audit_ready=True,
        governance_ready=True,
    )

    assert status.configured is True
    assert status.direct_post_available is True
    assert status.upload_draft_available is True
    assert status.native_scheduling_available is False
    assert status.dispatch_enabled is False
    assert "disabled" in status.message.casefold()


def test_exact_account_and_creator_identity_are_isolated():
    with pytest.raises(TikTokIntegrationError, match="do not match"):
        _intent(
            account=PublishingAccountReference(
                "account-b", PublishingPlatform.TIKTOK
            )
        )
    with pytest.raises(TikTokIntegrationError, match="not configured"):
        _intent(
            account=PublishingAccountReference(
                "account-a", PublishingPlatform.INSTAGRAM
            )
        )


def test_privacy_must_be_explicit_and_returned_by_creator_info():
    with pytest.raises(TikTokIntegrationError, match="unavailable"):
        _intent(privacy_level=TikTokPrivacyLevel.MUTUAL_FOLLOW_FRIENDS)
    with pytest.raises(TikTokIntegrationError, match="privacy"):
        _intent(privacy_level=None)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"allow_duet": True}, "duet"),
        ({"music_usage_confirmed": False}, "music usage"),
        ({"user_confirmed": False}, "confirmation"),
    ],
)
def test_interactions_and_required_confirmations_fail_closed(changes, message):
    with pytest.raises(TikTokIntegrationError, match=message):
        _intent(**changes)


def test_media_duration_and_title_rules_are_enforced():
    with pytest.raises(TikTokIntegrationError, match="unsupported"):
        _intent(media_path=Path("payload.exe"))
    with pytest.raises(TikTokIntegrationError, match="duration"):
        _intent(duration_seconds=181)
    with pytest.raises(TikTokIntegrationError, match="2200"):
        _intent(title="x" * 2201)


def test_native_scheduling_is_rejected_not_simulated():
    with pytest.raises(TikTokIntegrationError, match="not submitted"):
        _intent(scheduled_at=datetime(2026, 8, 13, 9, tzinfo=UTC))


def test_offline_integration_exposes_no_transport_or_credential_surface():
    integration = TikTokOfflineIntegration()

    assert integration.validate_intent(_intent()).creator.creator_id == "creator-a"
    assert not hasattr(integration, "submit")
    assert not hasattr(integration, "credentials")
    assert not hasattr(integration, "transport")
