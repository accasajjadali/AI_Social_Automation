"""Qt-free subtitle list and selection state over the shared editing session."""
from dataclasses import dataclass
from pathlib import Path
from app.domain.editing import TimeValue, TrackType
from app.domain.editing.subtitles import SubtitleTrack, format_srt, parse_srt

@dataclass(frozen=True)
class SubtitleCueView:
    cue_id: str; index: int; start: TimeValue; end: TimeValue; duration: TimeValue; text: str; selected: bool

@dataclass(frozen=True)
class SubtitlePanelState:
    project_id: str | None; track_id: str | None; cues: tuple[SubtitleCueView, ...]; selected_cue_id: str | None
    empty_reason: str | None; can_add: bool; can_edit: bool; can_delete: bool; can_previous: bool; can_next: bool; message: str = ""

class SubtitlePanelController:
    """Selection-only controller; subtitle persistence remains in the injected repository."""
    def __init__(self, project_session, repository=None):
        self.project_session, self.repository, self.selected_cue_id, self._project_id = project_session, repository, None, None; self._history=[];self._cursor=-1;self._history_track=None
    def _track(self):
        project = self.project_session.current_project
        if project is None: return None, None
        return project, next((track for track in project.timeline.tracks if track.track_type is TrackType.SUBTITLE), None)
    def refresh(self):
        project, track = self._track()
        if project is None:
            self.selected_cue_id = None; self._project_id = None
            return SubtitlePanelState(None, None, (), None, "No project is open.", False, False, False, False, False)
        if project.id != self._project_id: self.selected_cue_id = None; self._project_id = project.id
        if track is None:
            return SubtitlePanelState(project.id, None, (), None, "No subtitle track is available.", False, False, False, False, False)
        cues = () if self.repository is None else self.repository.load_subtitles(track.id).cues
        if track.id != self._history_track:
            self._history_track=track.id;self._history=[SubtitleTrack(cues)];self._cursor=0
        views = tuple(SubtitleCueView(f"{track.id}:{index}", index, cue.start, cue.end, cue.end-cue.start, cue.text, f"{track.id}:{index}" == self.selected_cue_id) for index, cue in enumerate(cues))
        valid = {cue.cue_id for cue in views}
        if self.selected_cue_id not in valid: self.selected_cue_id = None; views = tuple(SubtitleCueView(c.cue_id,c.index,c.start,c.end,c.duration,c.text,False) for c in views)
        selected_index = next((cue.index for cue in views if cue.cue_id == self.selected_cue_id), None)
        return SubtitlePanelState(project.id, track.id, views, self.selected_cue_id, "No subtitle cues." if not views else None, True, selected_index is not None, selected_index is not None, selected_index is not None and selected_index > 0, selected_index is not None and selected_index < len(views)-1)
    def select(self, cue_id):
        state = self.refresh()
        if cue_id is not None and cue_id not in {cue.cue_id for cue in state.cues}: raise ValueError("Selected subtitle cue is unavailable")
        self.selected_cue_id = cue_id; return self.refresh()
    def clear_selection(self): self.selected_cue_id = None; return self.refresh()
    def select_first(self):
        state = self.refresh(); return self.select(state.cues[0].cue_id) if state.cues else state
    def previous(self):
        state = self.refresh()
        if not state.can_previous: return state
        return self.select(state.cues[next(i for i,c in enumerate(state.cues) if c.cue_id == state.selected_cue_id)-1].cue_id)
    def next(self):
        state = self.refresh()
        if not state.can_next: return state
        return self.select(state.cues[next(i for i,c in enumerate(state.cues) if c.cue_id == state.selected_cue_id)+1].cue_id)
    def replace_from_srt(self, source):
        state=self.refresh()
        if state.track_id is None or self.repository is None: return SubtitlePanelState(**{**state.__dict__,"message":"No subtitle track is available."})
        try: parsed=parse_srt(Path(source).read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, ValueError, Exception) as error: return SubtitlePanelState(**{**state.__dict__,"message":f"Could not import subtitles: {error}"})
        try: self.repository.save_subtitles(state.track_id,parsed)
        except Exception as error: return SubtitlePanelState(**{**state.__dict__,"message":f"Could not save subtitles: {error}"})
        self._history=self._history[:self._cursor+1]+[parsed];self._cursor=len(self._history)-1;self.selected_cue_id=f"{state.track_id}:0" if parsed.cues else None
        return self.refresh()
    def undo(self): return self._restore(-1,"Nothing to undo")
    def redo(self): return self._restore(1,"Nothing to redo")
    def _restore(self,direction,message):
        state=self.refresh();target=self._cursor+direction
        if state.track_id is None or target<0 or target>=len(self._history):return SubtitlePanelState(**{**state.__dict__,"message":message})
        try:self.repository.save_subtitles(state.track_id,self._history[target])
        except Exception as error:return SubtitlePanelState(**{**state.__dict__,"message":f"Could not save subtitles: {error}"})
        self._cursor=target;self.selected_cue_id=f"{state.track_id}:0" if self._history[target].cues else None;return self.refresh()
    def export_srt(self, destination):
        state=self.refresh()
        if state.track_id is None or self.repository is None: return "No subtitle track is available."
        try:
            output=Path(destination); temporary=output.with_name(f"{output.name}.tmp")
            temporary.write_text(format_srt(self.repository.load_subtitles(state.track_id)),encoding="utf-8",newline="\n"); temporary.replace(output)
        except Exception as error: return f"Could not export subtitles: {error}"
        return ""
