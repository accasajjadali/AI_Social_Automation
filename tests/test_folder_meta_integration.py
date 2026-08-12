from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.application.meta_adapter_integration import (
    FacebookPageOfflineIntegration,
    InstagramProfessionalOfflineIntegration,
    MetaDestination,
    MetaDestinationKind,
    MetaIntegrationError,
    MetaPublicationIntent,
)
from app.domain.publishing import PublishingAccountReference, PublishingPlatform


def _destination(platform):
    kind = (
        MetaDestinationKind.FACEBOOK_PAGE
        if platform is PublishingPlatform.FACEBOOK
        else MetaDestinationKind.INSTAGRAM_PROFESSIONAL
    )
    return MetaDestination("account-a", "destination-a", platform, kind)


def _intent(platform, *, scheduled_at=None):
    return MetaPublicationIntent(
        PublishingAccountReference("account-a", platform),
        _destination(platform),
        Path("approved.mp4"),
        "Safe editable caption",
        scheduled_at,
    )


@pytest.mark.parametrize(
    ("integration", "platform", "kind"),
    [
        (
            FacebookPageOfflineIntegration(),
            PublishingPlatform.FACEBOOK,
            MetaDestinationKind.FACEBOOK_PAGE,
        ),
        (
            InstagramProfessionalOfflineIntegration(),
            PublishingPlatform.INSTAGRAM,
            MetaDestinationKind.INSTAGRAM_PROFESSIONAL,
        ),
    ],
)
def test_meta_integrations_declare_separate_fail_closed_capabilities(
    integration, platform, kind
):
    destination = _destination(platform)
    status = integration.status(
        destination,
        credential_ready=True,
        transport_ready=True,
        governance_ready=True,
    )

    assert integration.capabilities.platform is platform
    assert integration.capabilities.destination_kind is kind
    assert integration.capabilities.supports_native_scheduling is False
    assert status.configured is True
    assert status.dispatch_enabled is False
    assert "disabled" in status.message.casefold()


def test_exact_account_and_destination_identity_cannot_cross_routes():
    destination = _destination(PublishingPlatform.FACEBOOK)
    wrong_account = PublishingAccountReference("account-b", PublishingPlatform.FACEBOOK)

    with pytest.raises(MetaIntegrationError, match="do not match"):
        MetaPublicationIntent(
            wrong_account,
            destination,
            Path("approved.mp4"),
            "caption",
        )

    with pytest.raises(MetaIntegrationError, match="not configured"):
        InstagramProfessionalOfflineIntegration().validate_intent(
            _intent(PublishingPlatform.FACEBOOK)
        )


@pytest.mark.parametrize(
    ("platform", "kind"),
    [
        (PublishingPlatform.FACEBOOK, MetaDestinationKind.INSTAGRAM_PROFESSIONAL),
        (PublishingPlatform.INSTAGRAM, MetaDestinationKind.FACEBOOK_PAGE),
        (PublishingPlatform.YOUTUBE, MetaDestinationKind.FACEBOOK_PAGE),
    ],
)
def test_page_and_professional_destination_rules_are_enforced(platform, kind):
    with pytest.raises(MetaIntegrationError):
        MetaDestination("account", "destination", platform, kind)


@pytest.mark.parametrize(
    "integration,platform",
    [
        (FacebookPageOfflineIntegration(), PublishingPlatform.FACEBOOK),
        (InstagramProfessionalOfflineIntegration(), PublishingPlatform.INSTAGRAM),
    ],
)
def test_unapproved_native_scheduling_is_rejected_not_simulated(
    integration, platform
):
    intent = _intent(
        platform,
        scheduled_at=datetime(2026, 8, 13, 9, tzinfo=UTC),
    )
    with pytest.raises(MetaIntegrationError, match="not submitted"):
        integration.validate_intent(intent)


def test_media_caption_and_timezone_validation_are_sanitized():
    destination = _destination(PublishingPlatform.FACEBOOK)
    account = PublishingAccountReference("account-a", PublishingPlatform.FACEBOOK)

    with pytest.raises(MetaIntegrationError, match="unsupported"):
        MetaPublicationIntent(account, destination, Path("payload.exe"), "caption")
    with pytest.raises(MetaIntegrationError, match="2200"):
        MetaPublicationIntent(account, destination, Path("video.mp4"), "x" * 2201)
    with pytest.raises(MetaIntegrationError, match="timezone-aware"):
        MetaPublicationIntent(
            account,
            destination,
            Path("video.mp4"),
            "caption",
            datetime(2026, 8, 13, 9),
        )


def test_offline_integrations_expose_no_transport_or_credential_surface():
    for integration in (
        FacebookPageOfflineIntegration(),
        InstagramProfessionalOfflineIntegration(),
    ):
        assert not hasattr(integration, "submit")
        assert not hasattr(integration, "credentials")
        assert not hasattr(integration, "transport")
