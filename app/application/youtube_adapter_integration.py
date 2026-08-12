"""Fail-closed YouTube adapter integration for Folder-to-Publish.

This is deliberately an offline integration layer.  It maps an approved local
schedule into a typed native-schedule *intent*, reports why dispatch remains
blocked, and creates an existing YouTube adapter in its disabled state.  It
never constructs a Google client, reads credentials, or starts an upload.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.platforms.youtube_adapter import YouTubePublishConfiguration, YouTubePublishingAdapter


class YouTubeIntegrationError(ValueError):
    """Safe, non-secret YouTube setup or scheduling validation failure."""


@dataclass(frozen=True)
class YouTubeAdapterStatus:
    account_id: str
    channel_id: str
    configured: bool
    dispatch_enabled: bool
    message: str


@dataclass(frozen=True)
class YouTubeNativeScheduleIntent:
    """A local plan only; it is never evidence of remote scheduling."""

    account_id: str
    channel_id: str
    privacy: str
    publish_at: datetime
    dispatch_enabled: bool = False
    status: str = "approval_required"

    def __post_init__(self) -> None:
        if not isinstance(self.account_id, str) or not self.account_id.strip():
            raise YouTubeIntegrationError("YouTube account identity is required.")
        if not isinstance(self.channel_id, str) or not self.channel_id.strip():
            raise YouTubeIntegrationError("YouTube channel identity is required.")
        if self.privacy not in {"private", "unlisted", "public"}:
            raise YouTubeIntegrationError("YouTube privacy is invalid.")
        if not isinstance(self.publish_at, datetime) or self.publish_at.tzinfo is None:
            raise YouTubeIntegrationError("YouTube scheduling requires a timezone-aware time.")
        if self.dispatch_enabled or self.status != "approval_required":
            raise YouTubeIntegrationError("Remote YouTube dispatch requires governed activation.")


class YouTubeOfflineIntegration:
    """Adapter factory and native scheduling seam that fail closed by default."""

    @staticmethod
    def status(account: PublishingAccountReference, channel_id: str, *, credential_ready: bool = False,
               transport_ready: bool = False, governance_ready: bool = False) -> YouTubeAdapterStatus:
        if account.platform is not PublishingPlatform.YOUTUBE:
            raise YouTubeIntegrationError("Account is not configured for YouTube.")
        if not isinstance(channel_id, str) or not channel_id.strip():
            raise YouTubeIntegrationError("YouTube channel identity is required.")
        configured = bool(credential_ready and transport_ready and governance_ready)
        return YouTubeAdapterStatus(
            account.account_id, channel_id.strip(), configured, False,
            "YouTube dispatch is disabled until Google approval and governed activation are complete.",
        )

    @staticmethod
    def native_schedule(account: PublishingAccountReference, channel_id: str, privacy: str, publish_at: datetime) -> YouTubeNativeScheduleIntent:
        if account.platform is not PublishingPlatform.YOUTUBE:
            raise YouTubeIntegrationError("Account is not configured for YouTube.")
        return YouTubeNativeScheduleIntent(account.account_id, channel_id, privacy, publish_at)

    @staticmethod
    def disabled_adapter(*, credentials, credential_reference, configuration) -> YouTubePublishingAdapter:
        """Reuse the one existing adapter; no transport can be supplied here."""
        return YouTubePublishingAdapter(
            credentials=credentials,
            credential_reference=credential_reference,
            configuration=configuration,
            transport=None,
            enabled=False,
        )
