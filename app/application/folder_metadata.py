"""Secret-free handoff from approved folder outputs to typed metadata drafts.

This module deliberately stores nothing. It prepares approved local transcript,
clip, and rendered-output evidence for the existing metadata service, so the
GUI can keep returned fields editable in memory.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.application.channel_profiles import ChannelPlatform
from app.application.metadata_models import MetadataRequest, MetadataResult
from app.application.metadata_service import MetadataGenerationError, MetadataGenerationService


class FolderMetadataHandoffError(ValueError):
    """Safe, actionable local handoff validation failure."""


@dataclass(frozen=True)
class ApprovedMetadataContext:
    """Approved, mapping-scoped evidence used only for a generation request."""

    workspace_id: str
    mapping_id: str
    source_file_id: str
    source_fingerprint: str
    channel_profile_id: str
    transcript_id: str
    proposal_id: str
    rendered_output_id: str
    topic: str
    transcript_excerpt: str
    hook_candidate: str = ""

    def __post_init__(self) -> None:
        required = (
            "workspace_id", "mapping_id", "source_file_id", "source_fingerprint",
            "channel_profile_id", "transcript_id", "proposal_id", "rendered_output_id", "topic",
        )
        if any(not isinstance(getattr(self, field), str) or not getattr(self, field).strip() for field in required):
            raise FolderMetadataHandoffError("Approved folder metadata context is incomplete.")
        if not self.transcript_excerpt.strip() and not self.hook_candidate.strip():
            raise FolderMetadataHandoffError("Approved clip evidence is required for metadata.")

    def source_text(self) -> str:
        """Deterministic local context; never a path, credential, or persisted prompt."""
        parts = (self.hook_candidate.strip(), self.transcript_excerpt.strip(), "Approved rendered clip is ready.")
        return "\n".join(part for part in parts if part)


@dataclass(frozen=True)
class FolderMetadataDraft:
    """In-memory editable per-platform metadata result plus safe remediation."""

    platform: ChannelPlatform
    result: MetadataResult
    remediation: str | None = None


class FolderMetadataHandoffService:
    """Build per-platform requests through the sole injected metadata service."""

    def __init__(self, generation: MetadataGenerationService) -> None:
        self._generation = generation

    def generate(self, context: ApprovedMetadataContext, request: MetadataRequest) -> tuple[FolderMetadataDraft, ...]:
        if request.channel_profile_id != context.channel_profile_id:
            raise FolderMetadataHandoffError("The selected channel profile does not match this folder mapping.")
        drafts: list[FolderMetadataDraft] = []
        for platform in request.platforms:
            platform_request = request.model_copy(update={
                "topic": context.topic,
                "source_text": context.source_text(),
                "platforms": (platform,),
            })
            try:
                result = self._generation.generate(platform_request)
                drafts.append(FolderMetadataDraft(platform, result))
            except MetadataGenerationError:
                # The user can still edit a typed, empty local draft; no provider
                # detail, prompt, credential, or raw response is retained here.
                drafts.append(FolderMetadataDraft(
                    platform,
                    MetadataResult(
                        provider_id="offline-fallback",
                        channel_profile_id=context.channel_profile_id,
                        values={},
                        warnings=("Metadata is unavailable. Add or edit metadata locally before queueing.",),
                    ),
                    "Metadata generation is unavailable. Add or edit metadata locally before queueing.",
                ))
        return tuple(drafts)
