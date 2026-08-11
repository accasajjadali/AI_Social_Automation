"""Deterministic contracts for future local or remote editing analysis."""
from dataclasses import dataclass
from typing import Protocol
from app.domain.editing.time import TimeValue
from app.domain.editing.timeline import remove_clip
from app.domain.editing.models import Timeline

@dataclass(frozen=True)
class TranscriptSegment: start: TimeValue; end: TimeValue; text: str
@dataclass(frozen=True)
class Scene: start: TimeValue; end: TimeValue
@dataclass(frozen=True)
class SpeakerSegment: start: TimeValue; end: TimeValue; speaker: str
@dataclass(frozen=True)
class FaceObservation: position: TimeValue; label: str
@dataclass(frozen=True)
class HookCandidate: start: TimeValue; end: TimeValue; score: float
@dataclass(frozen=True)
class ClipScore: clip_id: str; score: float
@dataclass(frozen=True)
class HighlightCandidate: start: TimeValue; end: TimeValue; score: float
@dataclass(frozen=True)
class EditingRecommendation: operation: str; track_id: str; clip_id: str
@dataclass(frozen=True)
class EditingPlan: recommendations: tuple[EditingRecommendation, ...]
class AnalysisProvider(Protocol):
    def analyze(self, timeline: Timeline) -> EditingPlan: ...
def apply_editing_plan(timeline: Timeline, plan: EditingPlan) -> Timeline:
    from app.domain.editing.timeline import remove_track, add_track
    result=timeline
    for recommendation in plan.recommendations:
        if recommendation.operation != "remove_clip": continue
        track=next((track for track in result.tracks if track.id==recommendation.track_id), None)
        if track is None: continue
        result=add_track(remove_track(result, track.id), remove_clip(track, recommendation.clip_id))
    return result
