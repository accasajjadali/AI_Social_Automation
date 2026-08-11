"""Qt-free selected-clip audio-plan presentation over shared editor selection."""
from dataclasses import dataclass
from app.domain.editing.audio import AudioPlan
from app.domain.editing.time import TimeValue

@dataclass(frozen=True)
class AudioPanelState:
    project_id: str | None; clip_id: str | None; media_label: str | None
    timeline_start: TimeValue | None; timeline_end: TimeValue | None; duration: TimeValue | None
    plan: AudioPlan | None; editable: bool; empty_reason: str | None

class AudioPanelController:
    def __init__(self, timeline_controller, repository=None): self.timeline,self.repository=timeline_controller,repository;self._project_id=None;self._clip_id=None;self._history=[];self._cursor=-1
    def refresh(self):
        state=self.timeline.refresh();project=state.project
        if project is None:return AudioPanelState(None,None,None,None,None,None,None,False,"No project is open.")
        clip=next((clip for track in state.tracks for clip in track.clips if clip.id==state.selected_clip_id),None)
        if clip is None:return AudioPanelState(project.id,None,None,None,None,None,None,False,"No clip is selected.")
        if clip.id != self._clip_id:
            self._clip_id=clip.id;self._history=[];self._cursor=-1
        try: plan=self.repository.load_audio_plan(clip.id) if self.repository is not None else AudioPlan()
        except Exception: plan=AudioPlan()
        if not self._history:self._history=[plan];self._cursor=0
        asset=clip.media.asset;label=getattr(asset,"original_filename",None) or getattr(asset,"filename",None) or asset.id
        return AudioPanelState(project.id,clip.id,label,clip.timeline_start,clip.timeline_end,clip.duration,plan,True,None)
    def update(self, plan):
        state=self.refresh()
        if not state.editable:return state, "No clip is selected."
        if not isinstance(plan,AudioPlan):return state,"Audio plan is invalid."
        try:self.repository.update_audio_plan(state.clip_id,plan)
        except Exception as error:return state,f"Could not save audio plan: {error}"
        self._history=self._history[:self._cursor+1]+[plan];self._cursor=len(self._history)-1
        return self.refresh(),""
    def undo(self):return self._restore(-1,"Nothing to undo")
    def redo(self):return self._restore(1,"Nothing to redo")
    def _restore(self,direction,message):
        state=self.refresh();target=self._cursor+direction
        if not state.editable or target<0 or target>=len(self._history):return state,message
        try:self.repository.update_audio_plan(state.clip_id,self._history[target])
        except Exception as error:return state,f"Could not save audio plan: {error}"
        self._cursor=target;return self.refresh(),""
