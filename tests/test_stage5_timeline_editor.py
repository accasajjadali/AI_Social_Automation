from app.application.composition import ProjectSession
from app.application.timeline_editor import TimelineEditorController
from app.database.models import MediaAsset
from app.domain.editing import Clip, FrameRate, MediaReference, Project, Timeline, Track, TrackType


def _project():
    asset = MediaAsset(id="asset", workspace_id="w")
    clip = Clip(MediaReference(asset), "1/3", "0", "2", "clip")
    track = Track("Video", TrackType.VIDEO, (clip,), "track")
    return Project("Film", Timeline(FrameRate(30000, 1001), "2", (track,)), "project")


def test_timeline_editor_reads_shared_session_and_preserves_exact_playhead():
    session = ProjectSession(_project()); controller = TimelineEditorController(session)
    state = controller.set_playhead("1001/30000")
    assert state.project.id == "project" and state.tracks[0].id == "track"
    assert (state.playhead.numerator, state.playhead.denominator) == (1001, 30000)
    assert controller.select_clip("clip").selected_track_id == "track"


def test_timeline_editor_clears_stale_selection_and_rejects_invalid_state():
    session = ProjectSession(_project()); controller = TimelineEditorController(session)
    controller.select_track("track"); session.current_project = None
    assert controller.refresh().selected_track_id is None
    for value in ("bad", -1):
        try: controller.set_playhead(value)
        except ValueError: pass
        else: raise AssertionError("invalid playhead must be rejected")


def test_timeline_commands_persist_only_successful_exact_states_and_support_history():
    class Repository:
        def __init__(self): self.saved = []
        def save(self, project, workspace): self.saved.append(project); return project
    session = ProjectSession(_project()); repository = Repository(); controller = TimelineEditorController(session, repository, "w")
    assert controller.move_clip("track", "clip", "1001/30000").outcome == "success"
    assert (session.current_project.timeline.tracks[0].clips[0].timeline_start.numerator, session.current_project.timeline.tracks[0].clips[0].timeline_start.denominator) == (1001, 30000)
    assert controller.undo().outcome == "success" and session.current_project.timeline.tracks[0].clips[0].timeline_start == "1/3"
    assert controller.redo().outcome == "success" and len(repository.saved) == 3


def test_timeline_command_repository_failure_does_not_replace_session_or_history():
    class FailingRepository:
        def save(self, project, workspace): raise RuntimeError("disk unavailable")
    original = _project(); controller = TimelineEditorController(ProjectSession(original), FailingRepository(), "w")
    result = controller.move_clip("track", "clip", "1")
    assert result.outcome == "persistence_failure" and controller.project_session.current_project is original
    assert not result.state.can_undo
