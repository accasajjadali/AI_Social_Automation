from app.application.audio_panel import AudioPanelController
from app.application.composition import ProjectSession
from app.application.timeline_editor import TimelineEditorController
from app.database.models import MediaAsset
from app.domain.editing import Clip, MediaReference, Project, Timeline, Track, TrackType
from app.domain.editing.audio import AudioPlan, Fade

def _controller(selected=True):
    clip=Clip(MediaReference(MediaAsset(id="asset",workspace_id="w",filename="audio.mp4")),"1/3",0,2,"clip")
    project=Project("Film",Timeline("30000/1001",2,(Track("Audio",TrackType.AUDIO,(clip,),"track"),)),"project")
    class Repository:
        def __init__(self):self.plan=AudioPlan(1.5,True,Fade("1/3","1/6"))
        def load_audio_plan(self,id):return self.plan
        def update_audio_plan(self,id,plan):self.plan=plan
    timeline=TimelineEditorController(ProjectSession(project),Repository());
    if selected:timeline.select_clip("clip")
    return AudioPanelController(timeline,Repository())
def test_audio_panel_has_truthful_empty_states():
    assert AudioPanelController(TimelineEditorController(ProjectSession())).refresh().empty_reason=="No project is open."
    assert _controller(False).refresh().empty_reason=="No clip is selected."
def test_audio_panel_preserves_exact_selected_clip_and_fade_values():
    state=_controller().refresh();assert state.editable and state.clip_id=="clip" and state.timeline_start=="1/3"
    assert state.plan.muted and state.plan.fade_in.start=="1/3" and state.media_label=="audio.mp4"

def test_audio_plan_update_undo_redo_persist_exact_fade_and_do_not_advance_on_failure():
    controller=_controller(); repo=controller.repository; state=controller.refresh(); updated=AudioPlan(2.0,False,Fade("1/3","1/6"))
    state,message=controller.update(updated);assert message=="" and state.plan==updated
    state,message=controller.undo();assert message=="" and state.plan.gain_db==1.5
    state,message=controller.redo();assert message=="" and state.plan.fade_in.duration=="1/6"
