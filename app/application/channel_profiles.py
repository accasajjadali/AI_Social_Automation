"""Typed, secret-free channel profile contracts.

The objects in this module describe writing preferences only.  They deliberately
contain no account tokens, provider clients, or publishing behaviour.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
import json
import re
from typing import Any, Self
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ChannelPlatform(StrEnum):
    YOUTUBE = "youtube"
    YOUTUBE_SHORTS = "youtube_shorts"
    FACEBOOK = "facebook"
    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"
    LINKEDIN = "linkedin"
    X_TWITTER = "x_twitter"
    GENERIC = "generic"


# A shorter name is useful at API boundaries and keeps older callers readable.
Platform = ChannelPlatform


class ContentType(StrEnum):
    VIDEO = "video"
    SHORT_FORM_VIDEO = "short_form_video"
    IMAGE = "image"
    CAROUSEL = "carousel"
    TEXT = "text"
    ARTICLE = "article"
    LIVE = "live"


class EmojiPreference(StrEnum):
    NONE = "none"
    MINIMAL = "minimal"
    MODERATE = "moderate"
    FREQUENT = "frequent"


class CapitalizationPreference(StrEnum):
    SENTENCE_CASE = "sentence_case"
    TITLE_CASE = "title_case"
    LOWERCASE = "lowercase"
    UPPERCASE = "uppercase"
    PLATFORM_DEFAULT = "platform_default"


class ProfileModel(BaseModel):
    """Base configuration that keeps untrusted values out of error messages."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class HashtagRules(ProfileModel):

    min_count: int = Field(default=0, ge=0, le=100)
    max_count: int = Field(default=5, ge=0, le=100)
    max_length: int = Field(default=100, ge=1, le=100)
    include_branded: bool = False
    branded_hashtags: tuple[str, ...] = ()

    @field_validator("branded_hashtags")
    @classmethod
    def validate_hashtags(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        cleaned = tuple(value.strip().lstrip("#") for value in values)
        if any(not value for value in cleaned):
            raise ValueError("Hashtags must be non-empty.")
        if len({value.casefold() for value in cleaned}) != len(cleaned):
            raise ValueError("Hashtags must be unique.")
        return cleaned

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.min_count > self.max_count:
            raise ValueError("Hashtag min_count cannot exceed max_count.")
        if any(len(value) > self.max_length for value in self.branded_hashtags):
            raise ValueError("A hashtag exceeds max_length.")
        return self


class TextPreferences(ProfileModel):

    min_length: int = Field(default=0, ge=0, le=100_000)
    max_length: int = Field(ge=1, le=100_000)
    style: str = Field(default="", max_length=250)

    @field_validator("style")
    @classmethod
    def strip_style(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.min_length > self.max_length:
            raise ValueError("min_length cannot exceed max_length.")
        return self


class TitlePreferences(TextPreferences):
    max_length: int = Field(default=100, ge=1, le=100_000)


class DescriptionPreferences(TextPreferences):
    max_length: int = Field(default=5000, ge=1, le=100_000)


class ChannelProfile(ProfileModel):
    """Validated channel identity and content-generation preferences."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, validate_assignment=True)

    id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=120)
    platform: ChannelPlatform = ChannelPlatform.GENERIC
    language: str = Field(default="en", min_length=1, max_length=35)
    audience: str = Field(default="general", min_length=1, max_length=500)
    geography: tuple[str, ...] = ()
    niche: str = Field(default="general", min_length=1, max_length=250)
    brand_voice: str = Field(default="clear and authentic", min_length=1, max_length=1000)
    tone: tuple[str, ...] = ("helpful",)
    cta: str = Field(default="", max_length=1000)
    content_types: tuple[ContentType, ...] = ()
    hashtag_rules: HashtagRules = Field(default_factory=HashtagRules)
    keywords: tuple[str, ...] = ()
    required_phrases: tuple[str, ...] = ()
    forbidden_phrases: tuple[str, ...] = ()
    title_preferences: TitlePreferences = Field(default_factory=TitlePreferences)
    description_preferences: DescriptionPreferences = Field(default_factory=DescriptionPreferences)
    emoji_preference: EmojiPreference = EmojiPreference.MODERATE
    capitalization_preference: CapitalizationPreference = CapitalizationPreference.PLATFORM_DEFAULT
    hooks: tuple[str, ...] = ()
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("id")
    @classmethod
    def valid_id(cls, value: str) -> str:
        value = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value):
            raise ValueError("Profile ID has an invalid format.")
        return value

    @field_validator("name", "language", "audience", "niche", "brand_voice")
    @classmethod
    def non_empty_text(cls, value: str) -> str:
        if any(ord(character) < 32 or 127 <= ord(character) <= 159 for character in value):
            raise ValueError("Value contains unsupported characters.")
        value = value.strip()
        if not value:
            raise ValueError("Value must not be empty.")
        return value

    @field_validator("cta")
    @classmethod
    def strip_optional_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("tone", "geography", "keywords", "required_phrases", "forbidden_phrases", "hooks")
    @classmethod
    def clean_unique_items(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        cleaned = tuple(value.strip() for value in values)
        if any(not value for value in cleaned):
            raise ValueError("List entries must be non-empty strings.")
        if len({value.casefold() for value in cleaned}) != len(cleaned):
            raise ValueError("List entries must be unique.")
        if len(cleaned) > 100:
            raise ValueError("A preference list cannot contain more than 100 entries.")
        if any(len(value) > 500 for value in cleaned):
            raise ValueError("A preference entry cannot exceed 500 characters.")
        return cleaned

    @field_validator("content_types")
    @classmethod
    def unique_content_types(cls, values: tuple[ContentType, ...]) -> tuple[ContentType, ...]:
        if len(values) > len(ContentType):
            raise ValueError("Too many content types were provided.")
        if len(set(values)) != len(values):
            raise ValueError("Content types must be unique.")
        return values

    @field_validator("created_at", "updated_at")
    @classmethod
    def timestamps_must_be_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamps must include a timezone.")
        return value

    @model_validator(mode="after")
    def validate_profile(self) -> Self:
        if not self.tone:
            raise ValueError("At least one tone is required.")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at cannot precede created_at.")
        forbidden = {value.casefold() for value in self.forbidden_phrases}
        overlap = forbidden.intersection(value.casefold() for value in self.required_phrases)
        if overlap:
            raise ValueError("A phrase cannot be both required and forbidden.")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Self:
        return cls.model_validate(value)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    @classmethod
    def from_json(cls, value: str) -> Self:
        try:
            payload = json.loads(value)
        except (TypeError, json.JSONDecodeError) as error:
            raise ValueError("Channel profile JSON is invalid.") from error
        if not isinstance(payload, dict):
            raise ValueError("Channel profile JSON must contain an object.")
        return cls.from_dict(payload)


class ChannelProfiles(ProfileModel):
    """A serializable profile collection with globally unique profile IDs."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    profiles: list[ChannelProfile] = Field(default_factory=list)

    @field_validator("profiles")
    @classmethod
    def unique_ids(cls, profiles: list[ChannelProfile]) -> list[ChannelProfile]:
        ids = [profile.id for profile in profiles]
        if len(ids) != len(set(ids)):
            raise ValueError("Channel profile IDs must be unique.")
        return profiles

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Self:
        return cls.model_validate(value)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    @classmethod
    def from_json(cls, value: str) -> Self:
        try:
            payload = json.loads(value)
        except (TypeError, json.JSONDecodeError) as error:
            raise ValueError("Channel profile collection JSON is invalid.") from error
        if not isinstance(payload, dict):
            raise ValueError("Channel profile collection JSON must contain an object.")
        return cls.from_dict(payload)


ChannelProfileCollection = ChannelProfiles


_PLATFORM_DEFAULTS: dict[ChannelPlatform, dict[str, Any]] = {
    ChannelPlatform.YOUTUBE: {"title_max": 100, "description_max": 5000, "hashtags": 15},
    ChannelPlatform.YOUTUBE_SHORTS: {"title_max": 100, "description_max": 5000, "hashtags": 3},
    ChannelPlatform.FACEBOOK: {"title_max": 255, "description_max": 63206, "hashtags": 5},
    ChannelPlatform.INSTAGRAM: {"title_max": 125, "description_max": 2200, "hashtags": 30},
    ChannelPlatform.TIKTOK: {"title_max": 150, "description_max": 2200, "hashtags": 5},
    ChannelPlatform.LINKEDIN: {"title_max": 200, "description_max": 3000, "hashtags": 5},
    ChannelPlatform.X_TWITTER: {"title_max": 280, "description_max": 280, "hashtags": 3},
    ChannelPlatform.GENERIC: {"title_max": 100, "description_max": 2000, "hashtags": 5},
}


def platform_defaults(platform: ChannelPlatform | str, *, name: str | None = None) -> ChannelProfile:
    """Build a fresh profile using conservative platform-specific text limits."""
    try:
        selected = ChannelPlatform(platform)
    except (TypeError, ValueError) as error:
        raise ValueError("Channel platform is unsupported.") from error
    defaults = _PLATFORM_DEFAULTS[selected]
    return ChannelProfile(
        name=selected.value.replace("_", " ").title() if name is None else name,
        platform=selected,
        hashtag_rules=HashtagRules(max_count=defaults["hashtags"]),
        title_preferences=TitlePreferences(max_length=defaults["title_max"]),
        description_preferences=DescriptionPreferences(max_length=defaults["description_max"]),
    )


get_platform_defaults = platform_defaults
