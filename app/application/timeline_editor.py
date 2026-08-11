"""Qt-free timeline commands backed by immutable domain operations."""
from dataclasses import dataclass, replace
from app.domain.editing import TimeValue, Timeline, add_track, remove_track, add_clip, move_clip, trim_clip, split_clip, lift_clip, ripple_delete, duplicate_clip, insert_gap

@dataclass(frozen=True)
class TimelineEditorState:
    project: object | None; tracks: tuple; selected_track_id: str | None; selected_clip_id: str | None; playhead: TimeValue; dirty: bool = False; can_undo: bool = False; can_redo: bool = False

@dataclass(frozen=True)
class EditCommandResult:
    outcome: str; state: TimelineEditorState; message: str = ""; technical_error: str | None = None
    @property
    def selected_track_id(self): return self.state.selected_track_id
    @property
    def selected_clip_id(self): return self.state.selected_clip_id
    @property
    def playhead(self): return self.state.playhead

class TimelineEditorController:
    """Owns exact selection/history; persistence succeeds before session replacement."""
    def __init__(self, project_session, repository=None, workspace_id=None, history_limit=50):
        self.project_session, self.repository, self.workspace_id = project_session, repository, workspace_id
        self.selected_track_id = self.selected_clip_id = None; self.playhead = TimeValue(); self.history_limit = history_limit
        self._history = []; self._cursor = -1; self._project_id = None
    def _sync(self):
        project = self.project_session.current_project
        if (None if project is None else project.id) != self._project_id:
            self._project_id = None if project is None else project.id; self._history = [] if project is None else [project]; self._cursor = -1 if project is None else 0
            self.selected_track_id = self.selected_clip_id = None
    def refresh(self):
        self._sync(); project = self.project_session.current_project; tracks = () if project is None else project.timeline.tracks
        if self.selected_track_id not in {track.id for track in tracks}: self.selected_track_id = self.selected_clip_id = None
        elif self.selected_clip_id not in {clip.id for t in tracks if t.id == self.selected_track_id for clip in t.clips}: self.selected_clip_id = None
        return TimelineEditorState(project, tracks, self.selected_track_id, self.selected_clip_id, self.playhead, False, self._cursor > 0, 0 <= self._cursor < len(self._history) - 1)
    def _result(self, outcome, message="", detail=None): return EditCommandResult(outcome, self.refresh(), message, detail)
    def select_track(self, track_id):
        state = self.refresh()
        if track_id is not None and track_id not in {track.id for track in state.tracks}: raise ValueError("Selected track is unavailable")
        self.selected_track_id, self.selected_clip_id = track_id, None; return self.refresh()
    def select_clip(self, clip_id):
        state = self.refresh(); matches = [(t, c) for t in state.tracks for c in t.clips if c.id == clip_id]
        if clip_id is not None and not matches: raise ValueError("Selected clip is unavailable")
        self.selected_track_id = None if not matches else matches[0][0].id; self.selected_clip_id = clip_id; return self.refresh()
    def set_playhead(self, value):
        try: value = TimeValue(value)
        except Exception as error: raise ValueError("Playhead must be a valid non-negative time") from error
        if value < 0: raise ValueError("Playhead must be a valid non-negative time")
        self.playhead = value; return self.refresh()
    def _save(self, project, select_track=None, select_clip=None, history=True):
        previous = self.project_session.current_project
        try:
            if self.repository is not None: self.repository.save(project, self.workspace_id)
        except Exception as error: return self._result("persistence_failure", "Could not save timeline changes", str(error))
        self.project_session.current_project = project; self._project_id = project.id
        if history:
            self._history = self._history[:self._cursor + 1] + [project]
            self._history = self._history[-self.history_limit:]; self._cursor = len(self._history) - 1
        self.selected_track_id, self.selected_clip_id = select_track, select_clip
        return self._result("success")
    def _apply_track(self, track_id, operation, select_clip=None):
        state = self.refresh(); project = state.project
        if project is None: return self._result("unavailable", "Open a project first")
        track = next((item for item in project.timeline.tracks if item.id == track_id), None)
        if track is None: return self._result("validation_failure", "Selected track is unavailable")
        try: updated = operation(track)
        except Exception as error: return self._result("validation_failure", str(error))
        timeline = replace(project.timeline, tracks=tuple(updated if item.id == track_id else item for item in project.timeline.tracks))
        return self._save(replace(project, timeline=timeline), track_id, select_clip)
    def add_track(self, track):
        state = self.refresh()
        if state.project is None: return self._result("unavailable", "Open a project first")
        try: timeline = add_track(state.project.timeline, track)
        except Exception as error: return self._result("validation_failure", str(error))
        return self._save(replace(state.project, timeline=timeline), track.id)
    def remove_track(self, track_id):
        state = self.refresh()
        if state.project is None: return self._result("unavailable", "Open a project first")
        try: timeline = remove_track(state.project.timeline, track_id)
        except Exception as error: return self._result("validation_failure", str(error))
        return self._save(replace(state.project, timeline=timeline))
    def add_clip(self, track_id, clip): return self._apply_track(track_id, lambda t: add_clip(t, clip), clip.id)
    def move_clip(self, track_id, clip_id, start): return self._apply_track(track_id, lambda t: move_clip(t, clip_id, start), clip_id)
    def trim_clip(self, track_id, clip_id, source_in, source_out): return self._apply_track(track_id, lambda t: trim_clip(t, clip_id, source_in, source_out), clip_id)
    def split_clip(self, track_id, clip_id, position, **ids):
        result = self._apply_track(track_id, lambda t: split_clip(t, clip_id, position, **ids), ids.get("right_id"))
        return result
    def lift_clip(self, track_id, clip_id): return self._apply_track(track_id, lambda t: lift_clip(t, clip_id))
    def ripple_delete(self, track_id, clip_id): return self._apply_track(track_id, lambda t: ripple_delete(t, clip_id))
    def duplicate_clip(self, track_id, clip_id, destination, new_id): return self._apply_track(track_id, lambda t: duplicate_clip(t, clip_id, destination, new_id), new_id)
    def insert_gap(self, track_id, position, duration): return self._apply_track(track_id, lambda t: insert_gap(t, position, duration))
    def undo(self): return self._restore(-1, "Nothing to undo")
    def redo(self): return self._restore(1, "Nothing to redo")
    def _restore(self, direction, unavailable):
        self.refresh(); target = self._cursor + direction
        if target < 0 or target >= len(self._history): return self._result("unavailable", unavailable)
        result = self._save(self._history[target], history=False)
        if result.outcome == "success": self._cursor = target
        return result
