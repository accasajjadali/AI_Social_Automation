from app.application.composition import ProjectSession
from app.application.subtitle_panel import SubtitlePanelController
from app.domain.editing import Project, Timeline, Track, TrackType
from app.domain.editing.subtitles import SubtitleCue, SubtitleTrack

class Repository:
    def __init__(self, track): self.track = track; self.cues = SubtitleTrack((SubtitleCue("1/3","2/3","First"), SubtitleCue("3/4","1","Second")))
    def load_subtitles(self, track_id): return self.cues

def _project(): return Project("Film", Timeline(24, 0, (Track("Subtitles", TrackType.SUBTITLE, (), "subtitle"),)), "project")
def test_subtitle_panel_has_truthful_empty_state_without_project_or_cues():
    controller=SubtitlePanelController(ProjectSession())
    assert controller.refresh().empty_reason == "No project is open."
    controller=SubtitlePanelController(ProjectSession(_project()), Repository("subtitle")); controller.repository.cues=SubtitleTrack(())
    assert controller.refresh().empty_reason == "No subtitle cues."
def test_subtitle_panel_orders_exact_cues_and_uses_stable_selection_ids():
    controller=SubtitlePanelController(ProjectSession(_project()), Repository("subtitle")); state=controller.select_first()
    assert state.selected_cue_id == "subtitle:0" and (state.cues[0].start.numerator,state.cues[0].start.denominator)==(1,3)
    assert controller.next().selected_cue_id == "subtitle:1" and controller.previous().selected_cue_id == "subtitle:0"
def test_subtitle_panel_clears_stale_selection_on_project_switch():
    session=ProjectSession(_project()); controller=SubtitlePanelController(session,Repository("subtitle")); controller.select("subtitle:1")
    session.current_project=Project("Empty",Timeline(24,0),"other")
    assert controller.refresh().selected_cue_id is None and controller.refresh().empty_reason == "No subtitle track is available."
