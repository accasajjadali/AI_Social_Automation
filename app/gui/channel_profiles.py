"""Channel Profile management view using an injected workspace-bound service."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.application.channel_profiles import ChannelProfile, ChannelPlatform


@dataclass(frozen=True)
class ChannelProfileChange:
    """Typed, ID-based notification for a completed profile mutation."""

    action: str
    profile_id: str


class ChannelProfilesPage(QWidget):
    def __init__(self, controller, on_changed=None, confirm_delete=None) -> None:
        super().__init__()
        self.controller = controller
        self.on_changed = on_changed or (lambda _change: None)
        self.confirm_delete = confirm_delete or self._confirm_delete
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Channel Profiles"))
        self.message = QLabel(); self.message.setWordWrap(True); layout.addWidget(self.message)
        self.name = QLineEdit(); self.name.setAccessibleName("Profile name")
        self.platform = QComboBox(); self.platform.addItems([item.value for item in ChannelPlatform])
        layout.addWidget(self.name); layout.addWidget(self.platform)
        buttons = QHBoxLayout()
        self.save_button = QPushButton("Save"); self.duplicate_button = QPushButton("Duplicate")
        self.default_button = QPushButton("Set Default"); self.delete_button = QPushButton("Delete")
        self.refresh_button = QPushButton("Refresh")
        for button in (self.save_button, self.duplicate_button, self.default_button, self.delete_button, self.refresh_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.table = QTableWidget(0, 3); self.table.setHorizontalHeaderLabels(("Name", "Platform", "Default")); layout.addWidget(self.table)
        self.refresh_button.clicked.connect(self.refresh); self.save_button.clicked.connect(self.save)
        self.duplicate_button.clicked.connect(self.duplicate); self.default_button.clicked.connect(self.set_default)
        self.delete_button.clicked.connect(self.delete); self.refresh()

    def _confirm_delete(self) -> bool:
        return QMessageBox.question(
            self, "Delete Channel Profile", "Delete this Channel Profile?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        ) == QMessageBox.StandardButton.Yes

    def selected_id(self) -> str | None:
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        value = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return value if isinstance(value, str) and value else None

    def selected(self):
        profile_id = self.selected_id()
        return self.controller.service.get(profile_id) if profile_id else None

    def refresh(self) -> None:
        selected_id = self.selected_id()
        state = self.controller.refresh(); default = self.controller.service.get_default()
        self.table.setRowCount(len(state.profiles))
        selected_row = -1
        for row, profile in enumerate(state.profiles):
            values = (profile.name, profile.platform.value, "Yes" if default and default.id == profile.id else "")
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0: item.setData(Qt.ItemDataRole.UserRole, profile.id)
                self.table.setItem(row, column, item)
            if profile.id == selected_id: selected_row = row
        if selected_row >= 0: self.table.selectRow(selected_row)

    def _changed(self, action: str, profile_id: str) -> None:
        self.refresh(); self.on_changed(ChannelProfileChange(action, profile_id))

    def save(self) -> None:
        try:
            profile = self.controller.save(ChannelProfile(name=self.name.text(), platform=self.platform.currentText()))
        except Exception:
            self.message.setText("Profile could not be saved. Check the entered values.")
            return
        self.message.setText("Profile saved."); self._changed("saved", profile.id)

    def duplicate(self) -> None:
        profile = self.selected()
        if profile is None:
            self.message.setText("Select a profile to duplicate."); return
        try:
            duplicate = self.controller.duplicate(profile.id)
        except Exception:
            self.message.setText("Profile could not be duplicated."); return
        self.message.setText("Profile duplicated."); self._changed("duplicated", duplicate.id)

    def set_default(self) -> None:
        profile = self.selected()
        if profile is None:
            self.message.setText("Select a profile to set as default."); return
        try:
            self.controller.set_default(profile.id)
        except Exception:
            self.message.setText("Profile default could not be changed."); return
        self.message.setText("Default profile updated."); self._changed("default_changed", profile.id)

    def delete(self) -> None:
        profile = self.selected()
        if profile is None:
            self.message.setText("Select a profile to delete."); return
        if not self.confirm_delete(): return
        try:
            deleted = self.controller.delete(profile.id)
        except Exception:
            self.message.setText("Profile could not be deleted."); return
        if not deleted:
            self.message.setText("Profile could not be deleted."); return
        self.message.setText("Profile deleted."); self._changed("deleted", profile.id)
