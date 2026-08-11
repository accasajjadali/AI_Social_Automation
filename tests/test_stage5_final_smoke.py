import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.application.composition import compose_application
from app.application.settings import ApplicationSettingsController, LocalApplicationSettingsRepository
from app.gui.main_window import MainWindow


class Projects:
    def list(self, _workspace=None): return ()
    def recent(self, _limit=10, _workspace=None): return ()


def test_composed_main_window_starts_with_truthful_empty_state_and_shuts_down_cleanly(tmp_path):
    application = QApplication.instance() or QApplication([])
    settings = ApplicationSettingsController(LocalApplicationSettingsRepository(tmp_path / "settings.json"))
    container = compose_application(project_repository=Projects(), workspace_id="workspace", settings_controller=settings)
    window = MainWindow(container=container, rename_provider=lambda _name: None, confirm_delete=lambda: False)
    assert "Media assets: 0" in window.dashboard_label.text()
    assert window.settings_page.controller is settings
    window.close(); application.processEvents()
    assert container.shutdown.state.is_complete and container.dashboard._disposed
