"""Offline-safe Facebook Page and Instagram Professional integrations.

These integrations validate exact destination identity and declared capability.
They intentionally expose no credential, SDK, HTTP, upload, or dispatch surface.
Approved Graph transports can be injected through the existing governed adapter
boundary only after EXT-04 and EXT-07 are complete.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from app.domain.publishing import PublishingAccountReference, PublishingPlatform


class MetaIntegrationError(ValueError):
    """Safe validation error that contains no provider response or secret."""


class MetaDestinationKind(StrEnum):
    FACEBOOK_PAGE = "facebook_page"
    INSTAGRAM_PROFESSIONAL = "instagram_professional"


@dataclass(frozen=True)
class MetaDestination:
    account_id: str
    destination_id: str
    platform: PublishingPlatform
    kind: MetaDestinationKind

    def __post_init__(self) -> None:
        for field in ("account_id", "destination_id"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise MetaIntegrationError(f"Meta {field.replace('_', ' ')} is required.")
            object.__setattr__(self, field, value.strip())
        object.__setattr__(self, "platform", PublishingPlatform.parse(self.platform))
        try:
            kind = MetaDestinationKind(self.kind)
        except (TypeError, ValueError) as error:
            raise MetaIntegrationError("Meta destination type is unsupported.") from error
        object.__setattr__(self, "kind", kind)
        expected = {
            PublishingPlatform.FACEBOOK: MetaDestinationKind.FACEBOOK_PAGE,
            PublishingPlatform.INSTAGRAM: MetaDestinationKind.INSTAGRAM_PROFESSIONAL,
        }
        if self.platform not in expected or expected[self.platform] is not self.kind:
            raise MetaIntegrationError("Meta destination type does not match its platform.")


@dataclass(frozen=True)
class MetaAdapterCapabilities:
    platform: PublishingPlatform
    destination_kind: MetaDestinationKind
    supports_video: bool = True
    supports_reels: bool = True
    supports_native_scheduling: bool = False


@dataclass(frozen=True)
class MetaPublicationIntent:
    account: PublishingAccountReference
    destination: MetaDestination
    media_path: Path
    caption: str
    scheduled_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.account, PublishingAccountReference):
            raise MetaIntegrationError("A configured Meta account is required.")
        if not isinstance(self.destination, MetaDestination):
            raise MetaIntegrationError("An exact Meta destination is required.")
        if (
            self.account.account_id != self.destination.account_id
            or self.account.platform is not self.destination.platform
        ):
            raise MetaIntegrationError("Meta account and destination identity do not match.")
        if not isinstance(self.media_path, (str, Path)) or not str(self.media_path).strip():
            raise MetaIntegrationError("Meta media path is required.")
        path = Path(self.media_path)
        if path.suffix.casefold() not in {".mp4", ".mov", ".m4v"}:
            raise MetaIntegrationError("Meta media type is unsupported.")
        object.__setattr__(self, "media_path", path)
        if not isinstance(self.caption, str) or len(self.caption) > 2200:
            raise MetaIntegrationError("Meta caption must contain at most 2200 characters.")
        if self.scheduled_at is not None and (
            not isinstance(self.scheduled_at, datetime)
            or self.scheduled_at.tzinfo is None
            or self.scheduled_at.utcoffset() is None
        ):
            raise MetaIntegrationError("Meta scheduling requires a timezone-aware time.")


@dataclass(frozen=True)
class MetaAdapterStatus:
    platform: PublishingPlatform
    destination_id: str
    configured: bool
    dispatch_enabled: bool
    message: str


class _OfflineMetaIntegration:
    platform: PublishingPlatform
    destination_kind: MetaDestinationKind

    @property
    def capabilities(self) -> MetaAdapterCapabilities:
        return MetaAdapterCapabilities(self.platform, self.destination_kind)

    def status(
        self,
        destination: MetaDestination,
        *,
        credential_ready: bool = False,
        transport_ready: bool = False,
        governance_ready: bool = False,
    ) -> MetaAdapterStatus:
        self._require_destination(destination)
        configured = bool(credential_ready and transport_ready and governance_ready)
        return MetaAdapterStatus(
            self.platform,
            destination.destination_id,
            configured,
            False,
            "Meta dispatch is disabled until platform approval and governed activation are complete.",
        )

    def validate_intent(self, intent: MetaPublicationIntent) -> MetaPublicationIntent:
        if not isinstance(intent, MetaPublicationIntent):
            raise MetaIntegrationError("Meta publication intent is invalid.")
        self._require_destination(intent.destination)
        if intent.scheduled_at is not None and not self.capabilities.supports_native_scheduling:
            raise MetaIntegrationError(
                "Native scheduling is unavailable for this Meta integration; "
                "the request was not submitted."
            )
        return intent

    def _require_destination(self, destination: MetaDestination) -> None:
        if (
            not isinstance(destination, MetaDestination)
            or destination.platform is not self.platform
            or destination.kind is not self.destination_kind
        ):
            raise MetaIntegrationError("Meta destination is not configured for this adapter.")


class FacebookPageOfflineIntegration(_OfflineMetaIntegration):
    platform = PublishingPlatform.FACEBOOK
    destination_kind = MetaDestinationKind.FACEBOOK_PAGE


class InstagramProfessionalOfflineIntegration(_OfflineMetaIntegration):
    platform = PublishingPlatform.INSTAGRAM
    destination_kind = MetaDestinationKind.INSTAGRAM_PROFESSIONAL
