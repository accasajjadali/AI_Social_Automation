import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from app.application.composition import compose_application
from app.gui.main_window import MainWindow


class Record:
    frame_rate_numerator = 30000
    frame_rate_denominator = 1001
    def __init__(self, project_id="p", name="Film"):
        self.id, self.name = project_id, name
        self.timeline = type("Timeline", (), {"tracks": ()})()


class Repository:
    def __init__(self): self.records = [Record()]; self.deleted = []
    def list(self, workspace_id=None): return tuple(self.records)
    def recent(self, limit=10, workspace_id=None): return tuple(self.records[:limit])
    def load(self, project_id): return next((record for record in self.records if record.id == project_id), None)
    def rename(self, project_id, name): self.load(project_id).name = name
    def delete(self, project_id): self.deleted.append(project_id); self.records = [record for record in self.records if record.id != project_id]
    def duplicate(self, project_id, name=None):
        original = self.load(project_id); copy = Record("copy", name or f"{original.name} copy"); self.records.append(copy); return copy
    def save(self, project, workspace_id=None): self.records.append(project); return project


def _application(): return QApplication.instance() or QApplication([])


def test_main_window_injects_composed_project_dependencies_and_opens_editor():
    _application(); repository = Repository(); container = compose_application(project_repository=repository, workspace_id="w")
    window = MainWindow(container=container, rename_provider=lambda current: "Renamed", confirm_delete=lambda: False)
    page = window.projects_page
    assert page.list_controller is container.project_list
    assert page.creation_controller is container.project_creation
    page.list.setCurrentRow(0); page.rename()
    assert repository.load("p").name == "Renamed"
    page.open()
    assert container.project_session.current_project.id == "p"
    assert window.navigation.currentRow() == 3
    assert window.timeline_page.tracks.count() == 0
    page.delete()
    assert repository.deleted == []
    window.close()


def test_projects_page_delete_and_duplicate_refresh_injected_repository_state():
    _application(); repository = Repository(); container = compose_application(project_repository=repository, workspace_id="w")
    window = MainWindow(container=container, confirm_delete=lambda: True)
    page = window.projects_page; page.list.setCurrentRow(0)
    page.duplicate()
    assert page.list.count() == 2 and container.project_list.selected_id == "copy"
    page.delete()
    assert repository.deleted == ["copy"] and page.list.count() == 1
    window.close()
