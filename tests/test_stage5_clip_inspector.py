from app.application.clip_inspector import ClipInspectorController
from app.application.composition import ProjectSession
from app.application.timeline_editor import TimelineEditorController
from app.database.models import MediaAsset
from app.domain.editing import Clip, MediaReference, Project, Timeline, Track, TrackType

def _controller():
    clip = Clip(MediaReference(MediaAsset(id="asset", workspace_id="w")), 0, 0, 2, "clip")
    project = Project("Film", Timeline(24, 2, (Track("Video", TrackType.VIDEO, (clip,), "track"),)), "project")
    class Repository:
        def save(self, project, workspace): return project
    timeline = TimelineEditorController(ProjectSession(project), Repository(), "w"); timeline.select_clip("clip")
    return ClipInspectorController(timeline)

def test_clip_inspector_reports_selected_clip_and_delegates_exact_move():
    inspector = _controller(); state = inspector.move_to("1001/30000")
    assert state.clip is not None and (state.clip.timeline_start.numerator, state.clip.timeline_start.denominator) == (1001, 30000)

def test_clip_inspector_handles_missing_selection_without_mutation():
    inspector = _controller(); inspector.timeline.select_clip(None)
    assert inspector.trim(0, 1).message == "Select a clip first"

def test_clip_inspector_view_preserves_exact_values_and_has_truthful_empty_state():
    inspector = _controller(); view = inspector.view()
    assert view.editable and (view.timeline_start.numerator, view.timeline_start.denominator) == (0, 1)
    inspector.timeline.select_clip(None)
    assert not inspector.view().editable and inspector.view().clip_id is None
