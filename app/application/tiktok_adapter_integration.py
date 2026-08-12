"""Offline-safe TikTok Content Posting integration.

The boundary models current creator-info, privacy, interaction, consent, and
media requirements without constructing a TikTok client, reading credentials,
transferring media, or dispatching a post. Live behavior remains gated by
EXT-05 and EXT-07.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from app.domain.publishing import PublishingAccountReference, PublishingPlatform


class TikTokIntegrationError(ValueError):
    """Safe validation error without provider response or credential data."""


class TikTokPrivacyLevel(StrEnum):
    PUBLIC_TO_EVERYONE = "PUBLIC_TO_EVERYONE"
    MUTUAL_FOLLOW_FRIENDS = "MUTUAL_FOLLOW_FRIENDS"
    FOLLOWER_OF_CREATOR = "FOLLOWER_OF_CREATOR"
    SELF_ONLY = "SELF_ONLY"


@dataclass(frozen=True)
class TikTokCreatorCapabilities:
    account_id: str
    creator_id: str
    privacy_level_options: tuple[TikTokPrivacyLevel, ...]
    comments_available: bool
    duet_available: bool
    stitch_available: bool
    maximum_video_duration_seconds: int

    def __post_init__(self) -> None:
        for field in ("account_id", "creator_id"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise TikTokIntegrationError(
                    f"TikTok {field.replace('_', ' ')} is required."
                )
            object.__setattr__(self, field, value.strip())
        if not isinstance(self.privacy_level_options, (tuple, list)):
            raise TikTokIntegrationError("TikTok privacy options are required.")
        try:
            options = tuple(
                TikTokPrivacyLevel(option) for option in self.privacy_level_options
            )
        except (TypeError, ValueError) as error:
            raise TikTokIntegrationError(
                "TikTok creator privacy options are invalid."
            ) from error
        if not options or len(set(options)) != len(options):
            raise TikTokIntegrationError(
                "TikTok creator privacy options must be unique and non-empty."
            )
        object.__setattr__(self, "privacy_level_options", options)
        for field in ("comments_available", "duet_available", "stitch_available"):
            if not isinstance(getattr(self, field), bool):
                raise TikTokIntegrationError(
                    "TikTok interaction capabilities must be boolean."
                )
        duration = self.maximum_video_duration_seconds
        if (
            isinstance(duration, bool)
            or not isinstance(duration, int)
            or not 1 <= duration <= 600
        ):
            raise TikTokIntegrationError(
                "TikTok creator video duration capability is invalid."
            )


@dataclass(frozen=True)
class TikTokPublicationIntent:
    account: PublishingAccountReference
    creator: TikTokCreatorCapabilities
    media_path: Path
    duration_seconds: int
    title: str
    privacy_level: TikTokPrivacyLevel
    allow_comments: bool
    allow_duet: bool
    allow_stitch: bool
    music_usage_confirmed: bool
    user_confirmed: bool
    scheduled_at: datetime | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.account, PublishingAccountReference)
            or self.account.platform is not PublishingPlatform.TIKTOK
        ):
            raise TikTokIntegrationError(
                "Account is not configured for TikTok."
            )
        if not isinstance(self.creator, TikTokCreatorCapabilities):
            raise TikTokIntegrationError(
                "Current TikTok creator capabilities are required."
            )
        if self.account.account_id != self.creator.account_id:
            raise TikTokIntegrationError(
                "TikTok account and creator identity do not match."
            )
        if not isinstance(self.media_path, (str, Path)) or not str(
            self.media_path
        ).strip():
            raise TikTokIntegrationError("TikTok media path is required.")
        path = Path(self.media_path)
        if path.suffix.casefold() not in {".mp4", ".mov", ".webm"}:
            raise TikTokIntegrationError("TikTok media type is unsupported.")
        object.__setattr__(self, "media_path", path)
        if (
            isinstance(self.duration_seconds, bool)
            or not isinstance(self.duration_seconds, int)
            or self.duration_seconds <= 0
            or self.duration_seconds
            > self.creator.maximum_video_duration_seconds
        ):
            raise TikTokIntegrationError(
                "TikTok video exceeds the creator duration capability."
            )
        if not isinstance(self.title, str) or len(self.title) > 2200:
            raise TikTokIntegrationError(
                "TikTok title must contain at most 2200 characters."
            )
        try:
            privacy = TikTokPrivacyLevel(self.privacy_level)
        except (TypeError, ValueError) as error:
            raise TikTokIntegrationError(
                "TikTok privacy selection is invalid."
            ) from error
        object.__setattr__(self, "privacy_level", privacy)
        if privacy not in self.creator.privacy_level_options:
            raise TikTokIntegrationError(
                "TikTok privacy selection is unavailable for this creator."
            )
        interactions = (
            ("comments", self.allow_comments, self.creator.comments_available),
            ("duet", self.allow_duet, self.creator.duet_available),
            ("stitch", self.allow_stitch, self.creator.stitch_available),
        )
        for name, selected, available in interactions:
            if not isinstance(selected, bool):
                raise TikTokIntegrationError(
                    "TikTok interaction selections must be boolean."
                )
            if selected and not available:
                raise TikTokIntegrationError(
                    f"TikTok {name} is unavailable for this creator."
                )
        if self.music_usage_confirmed is not True:
            raise TikTokIntegrationError(
                "TikTok music usage confirmation is required."
            )
        if self.user_confirmed is not True:
            raise TikTokIntegrationError(
                "Explicit TikTok publishing confirmation is required."
            )
        if self.scheduled_at is not None:
            raise TikTokIntegrationError(
                "TikTok native scheduling is not approved; "
                "the request was not submitted."
            )


@dataclass(frozen=True)
class TikTokAdapterStatus:
    creator_id: str
    configured: bool
    dispatch_enabled: bool
    direct_post_available: bool
    upload_draft_available: bool
    native_scheduling_available: bool
    message: str


class TikTokOfflineIntegration:
    """Capability validation only; intentionally has no submission method."""

    def status(
        self,
        creator: TikTokCreatorCapabilities,
        *,
        video_publish_scope_ready: bool = False,
        video_upload_scope_ready: bool = False,
        audit_ready: bool = False,
        governance_ready: bool = False,
    ) -> TikTokAdapterStatus:
        if not isinstance(creator, TikTokCreatorCapabilities):
            raise TikTokIntegrationError(
                "Current TikTok creator capabilities are required."
            )
        configured = bool(
            governance_ready
            and audit_ready
            and (video_publish_scope_ready or video_upload_scope_ready)
        )
        return TikTokAdapterStatus(
            creator.creator_id,
            configured,
            False,
            bool(video_publish_scope_ready and audit_ready),
            bool(video_upload_scope_ready),
            False,
            "TikTok dispatch is disabled until product approval and "
            "governed activation are complete.",
        )

    def validate_intent(
        self, intent: TikTokPublicationIntent
    ) -> TikTokPublicationIntent:
        if not isinstance(intent, TikTokPublicationIntent):
            raise TikTokIntegrationError(
                "TikTok publication intent is invalid."
            )
        return intent
