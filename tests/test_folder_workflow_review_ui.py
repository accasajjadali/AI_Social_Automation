import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.application.video_vision_analysis import VideoVisionDraft
from app.application.folder_workflow import VideoReview
from app.gui.folder_workflow import FolderWorkflowPage


class _Controller:
    def __init__(self):
        self.review_state = VideoReview(VideoVisionDraft(
            "Summary", "Hook", "Title", "Description",
            ("one", "two", "three", "four", "five"),
            ("#One", "#Two", "#Three"), "Guidance",
        ))
        self.approved_values = None

    def mappings(self):
        return (SimpleNamespace(id="mapping", platform=SimpleNamespace(value="youtube"), destination_identity="channel"),)

    def refresh(self, _mapping_id):
        return (SimpleNamespace(source_file_id="source", eligibility="pending", source_state="discovered", safe_error=None),)

    def schedule_notice(self, _mapping_id): return "Local review only."
    def schedule_preview(self, _mapping_id, *, count): raise ValueError
    def review(self, mapping_id, source_id):
        return self.review_state if (mapping_id, source_id) == ("mapping", "source") else None

    def approve(self, mapping_id, source_id, values):
        assert (mapping_id, source_id) == ("mapping", "source")
        self.approved_values = values
        self.review_state = VideoReview(VideoVisionDraft.from_mapping(values), True)
        return self.review_state


def test_review_fields_are_editable_and_explicit_approval_enables_continue():
    QApplication.instance() or QApplication([])
    controller = _Controller()
    page = FolderWorkflowPage(controller)
    page.table.selectRow(0)

    assert page.title.text() == "Title"
    assert not page.start_button.isEnabled()
    page.title.setText("Edited title")
    page.edit_guidance.setPlainText("Edited guidance")
    page.approve()

    assert controller.approved_values["title"] == "Edited title"
    assert controller.approved_values["edit_guidance"] == "Edited guidance"
    assert page.start_button.isEnabled()
    assert "No rendering, scheduling, uploading, or publishing" in page.message.text()
    page.close()
