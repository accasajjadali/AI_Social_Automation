import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from app.application.clip_inspector import ClipInspectorController
from app.application.composition import ProjectSession
from app.application.timeline_editor import TimelineEditorController
from app.database.models import MediaAsset
from app.domain.editing import Clip, MediaReference, Project, Timeline, Track, TrackType
from app.gui.clip_inspector import ClipInspectorPage

def _controller(fail=False):
    clip = Clip(MediaReference(MediaAsset(id="asset", workspace_id="w")), 0, 0, 2, "clip")
    project = Project("Film", Timeline(24, 2, (Track("Video", TrackType.VIDEO, (clip,), "track"),)), "project")
    class Repository:
        def save(self, project, workspace):
            if fail: raise RuntimeError("storage unavailable")
            return project
    timeline = TimelineEditorController(ProjectSession(project), Repository(), "w"); timeline.select_clip("clip")
    return ClipInspectorController(timeline)

def test_inspector_page_provider_runs_once_and_refreshes_only_after_success():
    app = QApplication.instance() or QApplication([]); calls=[]; refreshes=[]
    page = ClipInspectorPage(_controller(), move_provider=lambda view: calls.append(view.clip_id) or "1001/30000", on_changed=lambda: refreshes.append("ok"))
    page.move(); assert calls == ["clip"] and refreshes == ["ok"] and "1001/30000" in page.details.text()
    page.close()

def test_inspector_page_cancel_and_persistence_failure_keep_prior_display_without_callback():
    app = QApplication.instance() or QApplication([]); refreshes=[]
    page = ClipInspectorPage(_controller(True), move_provider=lambda view: "1", on_changed=lambda: refreshes.append("bad")); before=page.details.text()
    page.move(); assert refreshes == [] and page.details.text() == before
    page.move_provider=lambda view: None; page.move(); assert refreshes == []
    page.close()
