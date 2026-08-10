"""Typed, offline-safe contracts for Stage 10 metadata generation."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
import json
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.application.channel_profiles import ChannelPlatform, ContentType


class MetadataOutputType(StrEnum):
    TITLE="title"; DESCRIPTION="description"; CAPTION="caption"; HASHTAGS="hashtags"; KEYWORDS="keywords"; SEARCH_TAGS="search_tags"; CTA="cta"; THUMBNAIL_TEXT="thumbnail_text"; PINNED_COMMENT="pinned_comment"


class MetadataValidationError(ValueError): pass


class MetadataRequest(BaseModel):
    model_config=ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    channel_profile_id: str=Field(min_length=1,max_length=128)
    topic: str=""
    source_text: str=""
    content_type: ContentType
    platforms: tuple[ChannelPlatform,...]
    outputs: tuple[MetadataOutputType,...]
    counts: dict[MetadataOutputType,int]=Field(default_factory=dict)
    tone_override: str=""; language_override: str=""; cta_override: str=""; extra_instructions: str=""
    @field_validator("topic","source_text","tone_override","language_override","cta_override","extra_instructions")
    @classmethod
    def clean(cls,v:str)->str:return v.strip()
    @model_validator(mode="after")
    def valid(self)->Self:
        if not (self.topic or self.source_text): raise ValueError("A topic or source text is required.")
        if not self.platforms or not self.outputs: raise ValueError("At least one platform and output are required.")
        if len(set(self.platforms))!=len(self.platforms) or len(set(self.outputs))!=len(self.outputs): raise ValueError("Selections must be unique.")
        if any(key not in self.outputs or not 1<=value<=20 for key,value in self.counts.items()): raise ValueError("Output counts must be requested and between 1 and 20.")
        return self


class MetadataResult(BaseModel):
    model_config=ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    provider_id:str=Field(min_length=1,max_length=100); channel_profile_id:str=Field(min_length=1,max_length=128)
    generated_at:datetime=Field(default_factory=lambda:datetime.now(timezone.utc))
    values:dict[MetadataOutputType,tuple[str,...]]=Field(default_factory=dict)
    warnings:tuple[str,...]=()
    @field_validator("warnings")
    @classmethod
    def safe_warnings(cls,v:tuple[str,...])->tuple[str,...]:
        return tuple(item.strip()[:500] for item in v if item.strip())
    @model_validator(mode="after")
    def valid(self)->Self:
        if self.generated_at.tzinfo is None: raise ValueError("Generation timestamp must be timezone-aware.")
        if any(not item.strip() for items in self.values.values() for item in items): raise ValueError("Metadata values must be non-empty.")
        return self
    def to_json(self)->str:return self.model_dump_json()
    @classmethod
    def from_json(cls,value:str)->Self:
        try:return cls.model_validate_json(value)
        except Exception as error: raise MetadataValidationError("Metadata result is malformed.") from error
