import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from app.application.composition import ProjectSession
from app.application.timeline_editor import TimelineEditorController
from app.database.models import MediaAsset
from app.domain.editing import Clip, FrameRate, MediaReference, Project, Timeline, Track, TrackType
from app.gui.timeline_editor import TimelineEditorPage

def _project():
    clip = Clip(MediaReference(MediaAsset(id="asset", workspace_id="w")), 0, 0, 2, "clip")
    return Project("Film", Timeline(FrameRate(24, 1), 2, (Track("Video", TrackType.VIDEO, (clip,), "track"),)), "project")


def test_timeline_page_binds_undo_and_selected_clip_actions_without_widget_persistence():
    application = QApplication.instance() or QApplication([])
    class Repository:
        def save(self, project, workspace): return project
    controller = TimelineEditorController(ProjectSession(_project()), Repository(), "w"); page = TimelineEditorPage(controller)
    page.tracks.setCurrentRow(0); page.clips.setCurrentRow(0); assert page.lift_button.isEnabled()
    page.ripple_button.click(); assert page.undo_button.isEnabled()
    page.undo_button.click(); assert page.redo_button.isEnabled()
    page.close()


def test_timeline_page_uses_injected_add_track_provider_once_and_honours_cancel():
    application = QApplication.instance() or QApplication([])
    class Repository:
        def save(self, project, workspace): return project
    calls = []
    def provider(state):
        calls.append(state.project.id); return Track("Audio", TrackType.AUDIO, (), "audio")
    controller = TimelineEditorController(ProjectSession(_project()), Repository(), "w")
    page = TimelineEditorPage(controller, {"add_track": provider})
    page.add_track_button.click()
    assert calls == ["project"] and len(controller.refresh().tracks) == 2 and page.undo_button.isEnabled()
    page.command_providers["add_track"] = lambda state: None
    page.add_track_button.click()
    assert len(controller.refresh().tracks) == 2
    page.close()
