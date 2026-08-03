"""Strict, local publishing-domain value objects.

This foundation deliberately carries no account, credential, media, adapter,
or network behaviour.
"""
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class PublishingDomainError(ValueError):
    """A persisted or user-supplied publishing domain value is unsupported."""


class PublishingPlatform(StrEnum):
    FACEBOOK = "facebook"
    INSTAGRAM = "instagram"
    YOUTUBE = "youtube"
    TIKTOK = "tiktok"

    @classmethod
    def parse(cls, value: "PublishingPlatform | str") -> "PublishingPlatform":
        try:
            return cls(value)
        except (TypeError, ValueError) as error:
            raise PublishingDomainError(f"Unsupported publishing platform: {value!r}") from error

    def to_persisted(self) -> str:
        return self.value


class PublicationStatus(StrEnum):
    QUEUED = "queued"
    WAITING_FOR_SCHEDULE = "waiting_for_schedule"
    PROCESSING = "processing"
    PUBLISHED = "published"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @classmethod
    def parse(cls, value: "PublicationStatus | str") -> "PublicationStatus":
        try:
            return cls(value)
        except (TypeError, ValueError) as error:
            raise PublishingDomainError(f"Unsupported publication status: {value!r}") from error

    def to_persisted(self) -> str:
        return self.value


def _identifier(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PublishingDomainError(f"{field} is required.")
    return value


def _mapping(value: object, keys: set[str], kind: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping) or set(value) != keys:
        raise PublishingDomainError(f"Malformed {kind} reference.")
    return value


def _aware_timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise PublishingDomainError(f"{field} must be a timezone-aware datetime.")
    return value


def _parse_timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, str) or "T" not in value:
        raise PublishingDomainError(f"{field} must be a canonical ISO 8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise PublishingDomainError(f"{field} must be a canonical ISO 8601 timestamp.") from error
    _aware_timestamp(parsed, field)
    if parsed.isoformat() != value:
        raise PublishingDomainError(f"{field} must be a canonical ISO 8601 timestamp.")
    return parsed


def _safe_optional_text(value: object, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise PublishingDomainError(f"{field} must be a non-empty string when provided.")
    if "traceback" in value.casefold():
        raise PublishingDomainError(f"{field} must not contain traceback details.")
    return value


@dataclass(frozen=True)
class Caption:
    """Exact user-entered caption text; an empty caption is a valid draft."""

    text: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.text, str):
            raise PublishingDomainError("Caption text must be a string.")

    def to_persisted(self) -> str:
        return self.text

    @classmethod
    def from_persisted(cls, value: object) -> "Caption":
        if not isinstance(value, str):
            raise PublishingDomainError("Caption text must be a string.")
        return cls(value)


@dataclass(frozen=True)
class Hashtag:
    """Canonical tag text is stored without a leading display '#'."""

    text: str

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not self.text or self.text != self.text.strip():
            raise PublishingDomainError("Hashtag text is required.")
        if self.text.startswith("#"):
            raise PublishingDomainError("Hashtag text must not include '#'.")
        if any(character.isspace() for character in self.text):
            raise PublishingDomainError("Hashtag text must not contain whitespace.")

    def to_persisted(self) -> str:
        return self.text

    @classmethod
    def from_persisted(cls, value: object) -> "Hashtag":
        if not isinstance(value, str):
            raise PublishingDomainError("Hashtag text must be a string.")
        return cls(value)


@dataclass(frozen=True)
class Hashtags:
    """Deterministically ordered, duplicate-free immutable hashtag collection."""

    values: tuple[Hashtag, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.values, (tuple, list)) or not all(isinstance(tag, Hashtag) for tag in self.values):
            raise PublishingDomainError("Hashtags must contain hashtag values.")
        if len({tag.text for tag in self.values}) != len(self.values):
            raise PublishingDomainError("Duplicate hashtags are not allowed.")
        object.__setattr__(self, "values", tuple(sorted(self.values, key=lambda tag: tag.text)))

    def to_persisted(self) -> tuple[str, ...]:
        return tuple(tag.to_persisted() for tag in self.values)

    @classmethod
    def from_persisted(cls, value: object) -> "Hashtags":
        if not isinstance(value, (tuple, list)):
            raise PublishingDomainError("Hashtags must be a list.")
        return cls(tuple(Hashtag.from_persisted(tag) for tag in value))


@dataclass(frozen=True)
class SelectedPlatforms:
    """At least one explicitly selected platform, sorted by persisted value."""

    values: tuple[PublishingPlatform, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.values, (tuple, list)) or not self.values:
            raise PublishingDomainError("At least one publishing platform is required.")
        if not all(isinstance(platform, PublishingPlatform) for platform in self.values):
            raise PublishingDomainError("Selected platforms must be publishing platform values.")
        if len(set(self.values)) != len(self.values):
            raise PublishingDomainError("Duplicate publishing platforms are not allowed.")
        object.__setattr__(self, "values", tuple(sorted(self.values, key=lambda platform: platform.value)))

    def to_persisted(self) -> tuple[str, ...]:
        return tuple(platform.to_persisted() for platform in self.values)

    @classmethod
    def from_persisted(cls, value: object) -> "SelectedPlatforms":
        if not isinstance(value, (tuple, list)):
            raise PublishingDomainError("Selected platforms must be a list.")
        return cls(tuple(PublishingPlatform.parse(platform) for platform in value))


@dataclass(frozen=True)
class PublishingAccountReference:
    """A configured-account identity without any credential material."""

    account_id: str
    platform: PublishingPlatform

    def __post_init__(self) -> None:
        object.__setattr__(self, "account_id", _identifier(self.account_id, "Publishing account identifier"))
        object.__setattr__(self, "platform", PublishingPlatform.parse(self.platform))

    def to_dict(self) -> dict[str, str]:
        return {"account_id": self.account_id, "platform": self.platform.to_persisted()}

    @classmethod
    def from_dict(cls, value: object) -> "PublishingAccountReference":
        data = _mapping(value, {"account_id", "platform"}, "publishing account")
        return cls(_identifier(data["account_id"], "Publishing account identifier"), PublishingPlatform.parse(data["platform"]))


@dataclass(frozen=True)
class SelectedMediaReference:
    """Stable local-media identity; path handling is intentionally read-only."""

    media_id: str
    local_path: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "media_id", _identifier(self.media_id, "Selected media identifier"))
        if not isinstance(self.local_path, (str, Path)) or not str(self.local_path).strip():
            raise PublishingDomainError("Selected media path is required.")
        object.__setattr__(self, "local_path", Path(self.local_path))

    def to_dict(self) -> dict[str, str]:
        return {"media_id": self.media_id, "local_path": str(self.local_path)}

    @classmethod
    def from_dict(cls, value: object) -> "SelectedMediaReference":
        data = _mapping(value, {"media_id", "local_path"}, "selected media")
        return cls(_identifier(data["media_id"], "Selected media identifier"), data["local_path"])


@dataclass(frozen=True)
class PostDraft:
    """Validated local composition; it is neither a scheduled nor submitted post."""

    media: SelectedMediaReference
    caption: Caption
    hashtags: Hashtags
    platforms: SelectedPlatforms

    def __post_init__(self) -> None:
        if not isinstance(self.media, SelectedMediaReference):
            raise PublishingDomainError("Post draft requires a selected media reference.")
        if not isinstance(self.caption, Caption):
            raise PublishingDomainError("Post draft requires a caption value.")
        if not isinstance(self.hashtags, Hashtags):
            raise PublishingDomainError("Post draft requires hashtag values.")
        if not isinstance(self.platforms, SelectedPlatforms):
            raise PublishingDomainError("Post draft requires selected platform values.")

    def to_dict(self) -> dict[str, object]:
        return {
            "media": self.media.to_dict(),
            "caption": self.caption.to_persisted(),
            "hashtags": self.hashtags.to_persisted(),
            "platforms": self.platforms.to_persisted(),
        }

    @classmethod
    def from_dict(cls, value: object) -> "PostDraft":
        data = _mapping(value, {"media", "caption", "hashtags", "platforms"}, "post draft")
        return cls(
            SelectedMediaReference.from_dict(data["media"]),
            Caption.from_persisted(data["caption"]),
            Hashtags.from_persisted(data["hashtags"]),
            SelectedPlatforms.from_persisted(data["platforms"]),
        )


@dataclass(frozen=True)
class ScheduledPublication:
    """One-time, explicitly zoned future publication definition.

    Recurrence and next-run calculation intentionally belong to S6.6.
    """

    scheduled_publication_id: str
    draft: PostDraft
    scheduled_at: datetime
    timezone_name: str
    enabled: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "scheduled_publication_id", _identifier(self.scheduled_publication_id, "Scheduled publication identifier"))
        if not isinstance(self.draft, PostDraft):
            raise PublishingDomainError("Scheduled publication requires a post draft.")
        if not isinstance(self.timezone_name, str) or not self.timezone_name.strip():
            raise PublishingDomainError("Scheduled publication timezone is required.")
        try:
            zone = ZoneInfo(self.timezone_name)
        except ZoneInfoNotFoundError as error:
            raise PublishingDomainError(f"Unsupported scheduled publication timezone: {self.timezone_name!r}") from error
        timestamp = _aware_timestamp(self.scheduled_at, "Scheduled publication timestamp")
        if getattr(timestamp.tzinfo, "key", None) != zone.key:
            raise PublishingDomainError("Scheduled publication timestamp timezone must match timezone identity.")
        first_offset = timestamp.replace(fold=0).utcoffset()
        second_offset = timestamp.replace(fold=1).utcoffset()
        if first_offset != second_offset:
            raise PublishingDomainError("Scheduled publication timestamp must not be ambiguous.")
        if not isinstance(self.enabled, bool):
            raise PublishingDomainError("Scheduled publication enabled state must be boolean.")

    def to_dict(self) -> dict[str, object]:
        return {
            "scheduled_publication_id": self.scheduled_publication_id,
            "draft": self.draft.to_dict(),
            "scheduled_at": self.scheduled_at.isoformat(),
            "timezone_name": self.timezone_name,
            "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, value: object) -> "ScheduledPublication":
        data = _mapping(value, {"scheduled_publication_id", "draft", "scheduled_at", "timezone_name", "enabled"}, "scheduled publication")
        if not isinstance(data["timezone_name"], str):
            raise PublishingDomainError("Scheduled publication timezone is required.")
        try:
            zone = ZoneInfo(data["timezone_name"])
        except ZoneInfoNotFoundError as error:
            raise PublishingDomainError(f"Unsupported scheduled publication timezone: {data['timezone_name']!r}") from error
        timestamp = _parse_timestamp(data["scheduled_at"], "Scheduled publication timestamp").astimezone(zone)
        return cls(data["scheduled_publication_id"], PostDraft.from_dict(data["draft"]), timestamp, zone.key, data["enabled"])


@dataclass(frozen=True)
class PublicationAttempt:
    """Data-only publication attempt; it holds no exception or response object."""

    attempt_id: str
    scheduled_publication_id: str
    platform: PublishingPlatform
    attempt_number: int
    attempted_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "attempt_id", _identifier(self.attempt_id, "Publication attempt identifier"))
        object.__setattr__(self, "scheduled_publication_id", _identifier(self.scheduled_publication_id, "Scheduled publication identifier"))
        object.__setattr__(self, "platform", PublishingPlatform.parse(self.platform))
        if isinstance(self.attempt_number, bool) or not isinstance(self.attempt_number, int) or self.attempt_number <= 0:
            raise PublishingDomainError("Publication attempt number must be positive.")
        _aware_timestamp(self.attempted_at, "Publication attempt timestamp")

    def to_dict(self) -> dict[str, object]:
        return {"attempt_id": self.attempt_id, "scheduled_publication_id": self.scheduled_publication_id, "platform": self.platform.to_persisted(), "attempt_number": self.attempt_number, "attempted_at": self.attempted_at.isoformat()}

    @classmethod
    def from_dict(cls, value: object) -> "PublicationAttempt":
        data = _mapping(value, {"attempt_id", "scheduled_publication_id", "platform", "attempt_number", "attempted_at"}, "publication attempt")
        return cls(data["attempt_id"], data["scheduled_publication_id"], PublishingPlatform.parse(data["platform"]), data["attempt_number"], _parse_timestamp(data["attempted_at"], "Publication attempt timestamp"))


@dataclass(frozen=True)
class PublicationResult:
    """Safe terminal outcome for one attempt, without technical response data."""

    attempt_id: str
    status: PublicationStatus
    completed_at: datetime
    external_publication_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "attempt_id", _identifier(self.attempt_id, "Publication attempt identifier"))
        object.__setattr__(self, "status", PublicationStatus.parse(self.status))
        _aware_timestamp(self.completed_at, "Publication result timestamp")
        object.__setattr__(self, "external_publication_id", _safe_optional_text(self.external_publication_id, "External publication identifier"))
        object.__setattr__(self, "error_code", _safe_optional_text(self.error_code, "Publication error code"))
        object.__setattr__(self, "error_message", _safe_optional_text(self.error_message, "Publication error message"))
        if self.status not in {PublicationStatus.PUBLISHED, PublicationStatus.FAILED, PublicationStatus.CANCELLED}:
            raise PublishingDomainError("Publication result status must be terminal.")
        has_error = self.error_code is not None or self.error_message is not None
        if self.status is PublicationStatus.PUBLISHED and (has_error or self.external_publication_id is not None):
            if has_error:
                raise PublishingDomainError("Published result must not include an error.")
        elif self.status is PublicationStatus.FAILED:
            if not has_error:
                raise PublishingDomainError("Failed result requires a safe error detail.")
            if self.external_publication_id is not None:
                raise PublishingDomainError("Failed result must not include an external publication identifier.")
        elif self.status is PublicationStatus.CANCELLED and (has_error or self.external_publication_id is not None):
            raise PublishingDomainError("Cancelled result must not include error or external publication details.")

    def to_dict(self) -> dict[str, object]:
        return {"attempt_id": self.attempt_id, "status": self.status.to_persisted(), "completed_at": self.completed_at.isoformat(), "external_publication_id": self.external_publication_id, "error_code": self.error_code, "error_message": self.error_message}

    @classmethod
    def from_dict(cls, value: object) -> "PublicationResult":
        data = _mapping(value, {"attempt_id", "status", "completed_at", "external_publication_id", "error_code", "error_message"}, "publication result")
        return cls(data["attempt_id"], PublicationStatus.parse(data["status"]), _parse_timestamp(data["completed_at"], "Publication result timestamp"), data["external_publication_id"], data["error_code"], data["error_message"])
