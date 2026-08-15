import os
from datetime import UTC, datetime
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox

from app.application.video_vision_analysis import VideoVisionDraft
from app.application.folder_workflow import FolderWorkflowError, VideoReview
from app.gui.folder_workflow import FolderWorkflowPage, _Worker


class _Controller:
    def __init__(self):
        self.review_state = VideoReview(VideoVisionDraft(
            "Summary", "Hook", "Title", "Description",
            ("one", "two", "three", "four", "five"),
            ("#One", "#Two", "#Three"), "Guidance",
        ))
        self.approved_values = None
        self.automatic_enabled = False
        self.public_enabled = False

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

    def render_status(self, mapping_id, source_id):
        return getattr(self, "render_state", None)

    def render_approved(self, mapping_id, source_id, *, progress=None):
        self.progress_values = []
        if progress:
            for value in (10, 90, 100): self.progress_values.append(value); progress(value)
        self.render_state = SimpleNamespace(status="completed", progress=100, output_path="managed/render.mp4")
        return self.render_state

    def rendered_schedule_status(self, mapping_id, source_id):
        return getattr(self, "schedule_state", None)

    def schedule_rendered(self, mapping_id, source_id):
        self.schedule_state = SimpleNamespace(
            id="schedule",
            due_at=datetime(2026, 1, 1, 13, tzinfo=UTC),
            state="pending",
        )
        return self.schedule_state

    def youtube_pilot_status(self, mapping_id, source_id):
        return getattr(self, "pilot_state", None)

    def prepare_youtube_pilot(self, mapping_id, source_id):
        self.pilot_state = SimpleNamespace(upload_status="pending", title="Private pilot title")
        return self.pilot_state

    def scheduled_private_upload_status(self, mapping_id):
        message = (
            "Enabled: private first, then PUBLIC at the assigned time."
            if self.public_enabled
            else ("Enabled as PRIVATE." if self.automatic_enabled else "Disabled.")
        )
        return SimpleNamespace(
            enabled=self.automatic_enabled,
            public_enabled=self.public_enabled,
            message=message,
        )

    def enable_scheduled_private_uploads(self, mapping_id, source_id, *, confirmed):
        assert confirmed is True
        self.automatic_enabled = True
        return self.scheduled_private_upload_status(mapping_id)

    def disable_scheduled_private_uploads(self, mapping_id):
        self.automatic_enabled = False
        self.public_enabled = False
        return self.scheduled_private_upload_status(mapping_id)

    def enable_scheduled_public_publishing(self, mapping_id, source_id, *, confirmed):
        assert confirmed is True
        self.automatic_enabled = True
        self.public_enabled = True
        return self.scheduled_private_upload_status(mapping_id)

    def analyze_all(self, mapping_id):
        return SimpleNamespace(analyzed=2, failed=0)

    def approve_and_prepare_all_reviewed(self, mapping_id, *, confirmed):
        assert confirmed is True
        return SimpleNamespace(approved=2, rendered=2, scheduled=2, failed=0)

    def tick_scheduled_private_uploads(self): return ()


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


def test_render_approved_video_shows_progress_result_and_no_remote_action():
    QApplication.instance() or QApplication([])
    controller = _Controller(); controller.review_state = VideoReview(controller.review_state.draft, True)
    page = FolderWorkflowPage(controller); page.table.selectRow(0); page.load_review()
    assert page.render_button.isEnabled()
    def run_now(action, callback=None, with_progress=False):
        result = action(page._render_progress) if with_progress else action()
        (callback or page._done)(result, None)
    page._run = run_now
    page.render(); QApplication.processEvents()
    assert "completed (100%)" in page.render_status.text()
    assert controller.progress_values == [10, 90, 100]
    assert "ready for an explicit local schedule" in page.message.text()
    assert page.schedule_button.isEnabled()
    page.close()


def test_completed_render_can_be_assigned_to_local_schedule_once():
    QApplication.instance() or QApplication([])
    controller = _Controller()
    controller.review_state = VideoReview(controller.review_state.draft, True)
    controller.render_state = SimpleNamespace(
        status="completed", progress=100, output_path="managed/render.mp4"
    )
    page = FolderWorkflowPage(controller)
    page.table.selectRow(0)
    page.load_review()
    assert page.schedule_button.isEnabled()

    def run_now(action, callback=None, with_progress=False):
        result = action(page._render_progress) if with_progress else action()
        (callback or page._done)(result, None)

    page._run = run_now
    page.schedule_rendered()
    QApplication.processEvents()

    assert "2026-01-01T13:00:00+00:00" in page.scheduled_status.text()
    assert not page.schedule_button.isEnabled()
    assert "Nothing was uploaded or published" in page.message.text()
    page.close()


def test_local_schedule_can_prepare_one_private_youtube_pilot_without_upload():
    QApplication.instance() or QApplication([])
    controller = _Controller()
    controller.review_state = VideoReview(controller.review_state.draft, True)
    controller.render_state = SimpleNamespace(
        status="completed", progress=100, output_path="managed/render.mp4"
    )
    controller.schedule_state = SimpleNamespace(
        id="schedule",
        due_at=datetime(2026, 1, 1, 13, tzinfo=UTC),
        state="pending",
    )
    page = FolderWorkflowPage(controller)
    page.table.selectRow(0)
    page.load_review()
    assert page.pilot_button.isEnabled()

    def run_now(action, callback=None, with_progress=False):
        result = action(page._render_progress) if with_progress else action()
        (callback or page._done)(result, None)

    page._run = run_now
    page.prepare_pilot()
    QApplication.processEvents()

    assert "pending" in page.pilot_status.text().lower()
    assert "Private pilot title" in page.pilot_status.text()
    assert not page.pilot_button.isEnabled()
    assert "No credential was read and no upload was started" in page.message.text()
    page.close()


def test_worker_displays_only_known_safe_workflow_errors():
    QApplication.instance() or QApplication([])
    received = []

    safe = _Worker(lambda: (_ for _ in ()).throw(
        FolderWorkflowError("Local Ollama rejected the request: compatible detail.")
    ))
    safe.signals.done.connect(lambda result, error: received.append((result, error)))
    safe.run()

    unsafe = _Worker(lambda: (_ for _ in ()).throw(
        RuntimeError("credential material must stay private")
    ))
    unsafe.signals.done.connect(lambda result, error: received.append((result, error)))
    unsafe.run()

    assert received[0] == (
        None, "Local Ollama rejected the request: compatible detail."
    )
    assert received[1] == (None, "The local workflow action could not be completed.")


def test_verified_pilot_can_explicitly_enable_private_scheduled_uploads(monkeypatch):
    QApplication.instance() or QApplication([])
    controller = _Controller()
    controller.pilot_state = SimpleNamespace(
        upload_status="completed", title="Verified private pilot"
    )
    page = FolderWorkflowPage(controller)
    page.table.selectRow(0)
    page.load_review()
    assert page.enable_auto_button.isEnabled()

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )
    def run_now(action, callback=None, with_progress=False):
        result = action()
        (callback or page._done)(result, None)
    page._run = run_now

    page.enable_scheduled_private_uploads()

    assert controller.automatic_enabled
    assert "enabled" in page.automatic_status.text().lower()
    assert "private" in page.message.text().lower()
    assert page.disable_auto_button.isEnabled()
    page.close()


def test_verified_pilot_can_enable_native_scheduled_public_publishing(monkeypatch):
    QApplication.instance() or QApplication([])
    controller = _Controller()
    controller.pilot_state = SimpleNamespace(
        upload_status="completed", title="Verified private pilot"
    )
    page = FolderWorkflowPage(controller)
    page.table.selectRow(0)
    page.load_review()
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )
    page._run = lambda action, callback=None, with_progress=False: (
        callback or page._done
    )(action(), None)

    page.enable_scheduled_public_publishing()

    assert controller.public_enabled
    assert "public" in page.automatic_status.text().lower()
    page.close()


def test_one_confirmation_prepares_all_reviewed_videos(monkeypatch):
    QApplication.instance() or QApplication([])
    controller = _Controller()
    page = FolderWorkflowPage(controller)
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )
    page._run = lambda action, callback=None, with_progress=False: (
        callback or page._done
    )(action(), None)

    page.approve_reviewed_batch()

    assert "2 approved" in page.message.text()
    assert "2 rendered" in page.message.text()
    assert "2 scheduled" in page.message.text()
    page.close()
