"""Qt-free selected-clip inspector; edits delegate to the timeline command controller."""
from dataclasses import dataclass
from app.domain.editing import TimeValue

@dataclass(frozen=True)
class ClipInspectorState:
    clip: object | None; track_id: str | None; message: str = ""

@dataclass(frozen=True)
class ClipInspectorView:
    clip_id: str | None; media_label: str | None; track_id: str | None
    timeline_start: TimeValue | None; timeline_end: TimeValue | None; timeline_duration: TimeValue | None
    source_in: TimeValue | None; source_out: TimeValue | None; source_duration: TimeValue | None
    editable: bool; message: str = ""

class ClipInspectorController:
    def __init__(self, timeline_controller): self.timeline = timeline_controller
    def refresh(self):
        state = self.timeline.refresh()
        clip = next((clip for track in state.tracks for clip in track.clips if clip.id == state.selected_clip_id), None)
        return ClipInspectorState(clip, state.selected_track_id)
    def view(self):
        state = self.refresh(); clip = state.clip
        if clip is None:
            return ClipInspectorView(None, None, None, None, None, None, None, None, None, False, state.message)
        asset = clip.media.asset
        return ClipInspectorView(clip.id, getattr(asset, "original_filename", None) or getattr(asset, "managed_filename", None) or asset.id, state.track_id, clip.timeline_start, clip.timeline_end, clip.duration, clip.source_in, clip.source_out, clip.duration, True, state.message)
    def move_to(self, timeline_start):
        state = self.refresh()
        if state.clip is None or state.track_id is None: return ClipInspectorState(None, None, "Select a clip first")
        result = self.timeline.move_clip(state.track_id, state.clip.id, timeline_start)
        refreshed = self.refresh(); return ClipInspectorState(refreshed.clip, refreshed.track_id, result.message)
    def trim(self, source_in, source_out):
        state = self.refresh()
        if state.clip is None or state.track_id is None: return ClipInspectorState(None, None, "Select a clip first")
        result = self.timeline.trim_clip(state.track_id, state.clip.id, source_in, source_out)
        refreshed = self.refresh(); return ClipInspectorState(refreshed.clip, refreshed.track_id, result.message)
