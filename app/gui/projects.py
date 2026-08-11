"""Projects-page presentation binding; all persistence stays in controllers."""
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget


class ProjectsPage(QWidget):
    def __init__(self, list_controller, creation_controller=None, dialog_factory=None, on_open=None, rename_provider=None, confirm_delete=None, on_changed=None):
        super().__init__()
        self.list_controller, self.creation_controller = list_controller, creation_controller
        self.dialog_factory, self.on_open = dialog_factory, on_open
        self.rename_provider, self.confirm_delete, self.on_changed = rename_provider, confirm_delete, on_changed
        layout = QVBoxLayout(self)
        self.refresh_button = QPushButton("Refresh"); self.create_button = QPushButton("Create Project")
        self.open_button = QPushButton("Open"); self.rename_button = QPushButton("Rename")
        self.duplicate_button = QPushButton("Duplicate"); self.delete_button = QPushButton("Delete")
        buttons = QHBoxLayout()
        for button in (self.refresh_button, self.create_button, self.open_button, self.rename_button, self.duplicate_button, self.delete_button): buttons.addWidget(button)
        self.list = QListWidget(); self.empty = QLabel("No projects yet."); self.message = QLabel("")
        layout.addLayout(buttons); layout.addWidget(self.list); layout.addWidget(self.empty); layout.addWidget(self.message)
        self.refresh_button.clicked.connect(self.refresh); self.list.currentRowChanged.connect(self._select)
        self.open_button.clicked.connect(self.open); self.rename_button.clicked.connect(self.rename)
        self.duplicate_button.clicked.connect(self.duplicate); self.delete_button.clicked.connect(self.delete); self.create_button.clicked.connect(self.create)
        self.refresh()

    def refresh(self):
        state = self.list_controller.refresh(); self.list.clear()
        for project in state.projects:
            self.list.addItem(f"{project.name} - {project.frame_rate_numerator}/{project.frame_rate_denominator}")
            self.list.item(self.list.count() - 1).setData(256, project.id)
        for row in range(self.list.count()):
            if self.list.item(row).data(256) == state.selected_id:
                self.list.setCurrentRow(row); break
        self.empty.setVisible(not state.projects)

    def _select(self, row): self.list_controller.select(self.list.item(row).data(256) if row >= 0 else None)
    def _changed(self):
        self.refresh()
        if self.on_changed: self.on_changed()
    def _run(self, action):
        self.message.setText("")
        try: return action()
        except (ValueError, KeyError, TypeError) as error:
            self.message.setText(str(error)); return None
    def create(self):
        if self.dialog_factory and self.creation_controller:
            self.dialog_factory(self.creation_controller, self._created).show()
    def _created(self, project):
        self.list_controller.select(project.id); self._changed()
    def open(self):
        project = self._run(self.list_controller.open_selected)
        if project is not None and self.on_open: self.on_open(project)
    def duplicate(self):
        if self._run(self.list_controller.duplicate_selected) is not None: self._changed()
    def rename(self):
        if not self.rename_provider: return
        project = self._run(self.list_controller.open_selected)
        if project is None: return
        name = self.rename_provider(project.name)
        if name is not None and self._run(lambda: self.list_controller.rename_selected(name)) is not None: self._changed()
    def delete(self):
        if self.confirm_delete and not self.confirm_delete(): return
        if self._run(self.list_controller.delete_selected) is not None: self._changed()
