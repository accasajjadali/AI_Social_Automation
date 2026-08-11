"""Thin injected PySide dialog for exact project creation."""
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit

class CreateProjectDialog(QDialog):
    def __init__(self, controller, on_created=None, parent=None):
        super().__init__(parent);self.controller=controller;self.on_created=on_created;self.setWindowTitle("Create Project")
        layout=QFormLayout(self);self.name=QLineEdit();self.frame_rate=QComboBox();self.frame_rate.addItems(["24","25","30","30000/1001","60000/1001"]);self.message=QLabel("")
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Create|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(self.create);buttons.rejected.connect(self.reject)
        layout.addRow("Project name",self.name);layout.addRow("Frame rate",self.frame_rate);layout.addRow(self.message);layout.addRow(buttons)
    def create(self):
        try: project=self.controller.create(self.name.text(),self.frame_rate.currentText())
        except (ValueError,TypeError) as error:self.message.setText(str(error));return
        if self.on_created:self.on_created(project)
        self.accept()
