"""Build user-editable, non-destructive projects from reviewed clip proposals."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256

from app.application.moment_analysis import ClipProposal
from app.database.models import MediaAsset
from app.domain.editing import Clip, FrameRate, MediaReference, Project, TimeValue, Timeline, Track, TrackType
from app.domain.editing.exports import PRESETS, ExportSpec


class SubtitleDelivery(StrEnum):
    SIDECAR = "sidecar"
    BURN_IN = "burn_in"
    NONE = "none"


class CropStrategy(StrEnum):
    FIT = "fit"
    FILL_CENTER = "fill_center"
    MANUAL = "manual"


@dataclass(frozen=True)
class ShortFormEditOptions:
    preset_id: str
    crop_strategy: CropStrategy = CropStrategy.FILL_CENTER
    subtitle_delivery: SubtitleDelivery = SubtitleDelivery.SIDECAR
    place_hook: bool = True

    def __post_init__(self) -> None:
        if self.preset_id not in PRESETS:
            raise ValueError("A supported output preset is required.")


@dataclass(frozen=True)
class ShortFormEditPlan:
    """Provenance wrapper; the nested project remains editable by the user."""

    project: Project
    workspace_id: str
    mapping_id: str
    source_file_id: str
    source_fingerprint: str
    proposal_id: str
    preset: ExportSpec
    crop_strategy: CropStrategy
    subtitle_delivery: SubtitleDelivery
    hook_text: str | None

    def __post_init__(self) -> None:
        if not all((self.workspace_id, self.mapping_id, self.source_file_id, self.source_fingerprint, self.proposal_id)):
            raise ValueError("Edit-plan provenance is required.")


class ShortFormEditPlanBuilder:
    """Pure builder. It never changes the source asset or invokes rendering."""

    @staticmethod
    def _identifier(*parts: str) -> str:
        return sha256("|".join(parts).encode("utf-8")).hexdigest()[:32]

    def build(self, *, workspace_id: str, mapping_id: str, source_file_id: str,
              source_fingerprint: str, proposal: ClipProposal, media_asset: MediaAsset,
              options: ShortFormEditOptions) -> ShortFormEditPlan:
        if media_asset.workspace_id != workspace_id:
            raise ValueError("Source media is not in this workspace.")
        preset = PRESETS[options.preset_id]
        source_in = TimeValue(str(proposal.start_seconds))
        source_out = TimeValue(str(proposal.end_seconds))
        if source_out <= source_in:
            raise ValueError("Proposal timing is invalid.")
        project_id = self._identifier(workspace_id, mapping_id, source_file_id, source_fingerprint, proposal.id, options.preset_id)
        track_id = self._identifier(project_id, "video")
        clip_id = self._identifier(project_id, proposal.id, "clip")
        clip = Clip(MediaReference(media_asset), TimeValue(0), source_in, source_out, clip_id)
        project = Project(
            f"Short {proposal.rank}: {proposal.hook_candidate[:48]}",
            Timeline(FrameRate(preset.fps.numerator, preset.fps.denominator), source_out - source_in,
                     (Track("Source video", TrackType.VIDEO, (clip,), track_id),)),
            project_id,
        )
        return ShortFormEditPlan(project, workspace_id, mapping_id, source_file_id, source_fingerprint,
                                 proposal.id, preset, options.crop_strategy, options.subtitle_delivery,
                                 proposal.hook_candidate if options.place_hook else None)
