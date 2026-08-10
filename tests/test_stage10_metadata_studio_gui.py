import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.application.channel_profiles import ChannelPlatform, ChannelProfile, ContentType
from app.application.metadata_models import MetadataOutputType, MetadataResult
from app.application.ai_engine import AiEngine
from app.gui.metadata_studio import MetadataStudioPage
from PySide6.QtWidgets import QApplication


class QtBot:
    def addWidget(self, widget):
        widget.show()


def pytest_configure(config):
    QApplication.instance() or QApplication([])


import pytest


@pytest.fixture
def qtbot():
    QApplication.instance() or QApplication([])
    return QtBot()


class Profiles:
    def __init__(self): self.profile = ChannelProfile(id="profile", name="Demo")
    def list(self): return (self.profile,)
    def get_default(self): return self.profile


class Service:
    def __init__(self, result=None, failure=False): self.result, self.failure, self.requests, self.engine = result, failure, [], AiEngine.offline_default()
    def generate(self, request):
        self.requests.append(request)
        if self.failure: raise RuntimeError("unsafe provider detail")
        return self.result or MetadataResult(provider_id="mock", channel_profile_id="profile", values={MetadataOutputType.TITLE: ("Title",)})


class ImmediatePool:
    def start(self, worker): worker.run()


def page(qtbot, service=None):
    copied=[]; result = service or Service()
    widget=MetadataStudioPage(result, Profiles(), copied.append, ImmediatePool()); qtbot.addWidget(widget)
    widget.topic.setText("A topic")
    return widget, result, copied


def test_maps_inputs_selected_outputs_counts_and_edits_result(qtbot):
    widget, service, _ = page(qtbot)
    widget.output_enabled[MetadataOutputType.DESCRIPTION].setChecked(True); widget.counts[MetadataOutputType.DESCRIPTION].setValue(2)
    widget.tone.setText("friendly"); widget.language.setText("en"); widget.cta.setText("Subscribe")
    widget.generate()
    request = service.requests[0]
    assert request.channel_profile_id == "profile" and request.content_type is ContentType.VIDEO
    assert request.platforms == (ChannelPlatform.YOUTUBE,) and request.counts[MetadataOutputType.DESCRIPTION] == 2
    widget.outputs[MetadataOutputType.TITLE].setPlainText("Edited")
    assert widget.outputs[MetadataOutputType.TITLE].toPlainText() == "Edited"


def test_clear_and_copy_use_visible_edited_output(qtbot):
    widget, _, copied = page(qtbot)
    widget.outputs[MetadataOutputType.TITLE].setPlainText("Edited title")
    assert widget.copy_field(MetadataOutputType.TITLE) == "Edited title"
    assert "Edited title" in widget.copy_all() and copied[-1].startswith("Title:")
    widget.clear()
    assert not widget.outputs[MetadataOutputType.TITLE].toPlainText()


def test_failure_preserves_inputs_and_manual_work_and_sanitizes_error(qtbot):
    widget, _, _ = page(qtbot, Service(failure=True))
    widget.outputs[MetadataOutputType.TITLE].setPlainText("manual")
    widget.generate()
    assert widget.topic.text() == "A topic" and widget.outputs[MetadataOutputType.TITLE].toPlainText() == "manual"
    assert "unsafe" not in widget.status.text().lower() and widget.generate_button.isEnabled()


def test_cancel_ignores_late_result(qtbot):
    class DeferredPool:
        def __init__(self): self.started = 0
        def start(self, worker): self.started += 1; self.worker=worker
    pool=DeferredPool(); service=Service(); widget=MetadataStudioPage(service, Profiles(), thread_pool=pool); qtbot.addWidget(widget); widget.topic.setText("topic")
    widget.generate(); assert not widget.generate_button.isEnabled()
    widget.generate(); assert pool.started == 1
    widget.cancel(); pool.worker.run()
    assert not widget.outputs[MetadataOutputType.TITLE].toPlainText() and "cancelled" in widget.status.text().lower()


def test_provider_and_default_profile_state_are_visible(qtbot):
    widget, _, _ = page(qtbot)
    assert "Default" in widget.profile.currentText()
    assert "Provider:" in widget.provider_state.text()
