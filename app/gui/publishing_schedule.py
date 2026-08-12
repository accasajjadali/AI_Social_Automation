"""Recurring mapping schedule editor plus durable queue-status controls."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


class PublishingSchedulePage(QWidget):
    def __init__(self, scheduler, folder_workflow=None):
        super().__init__()
        self.scheduler = scheduler
        self.folder_workflow = folder_workflow
        layout = QVBoxLayout(self)

        editor = QGroupBox("Recurring posting times")
        form = QFormLayout(editor)
        self.mapping = QComboBox()
        self.timezone = QLineEdit("UTC")
        self.timezone.setPlaceholderText("e.g. America/Los_Angeles")
        self.slots = QLineEdit("09:00, 13:00, 17:00, 19:00")
        self.slots.setPlaceholderText("24-hour times separated by commas")
        self.execution_mode = QComboBox()
        self.execution_mode.addItem("Local desktop (laptop and app must be running)", "local_desktop")
        self.execution_mode.addItem("Platform-native (requires verified platform support)", "platform_native")
        self.missed_slots = QComboBox()
        self.missed_slots.addItem("Skip missed time", "skip")
        self.missed_slots.addItem("Use next available time", "next_available")
        self.preview_count = QSpinBox()
        self.preview_count.setRange(1, 100)
        self.preview_count.setValue(20)
        form.addRow("Folder/account mapping", self.mapping)
        form.addRow("Time zone", self.timezone)
        form.addRow("Daily posting times", self.slots)
        form.addRow("Execution", self.execution_mode)
        form.addRow("If the laptop missed a time", self.missed_slots)
        form.addRow("Preview videos", self.preview_count)
        editor_actions = QHBoxLayout()
        self.save_policy_button = QPushButton("Save recurring times")
        self.preview_button = QPushButton("Preview future times")
        editor_actions.addWidget(self.save_policy_button)
        editor_actions.addWidget(self.preview_button)
        form.addRow(editor_actions)
        self.preview_rows = QListWidget()
        form.addRow("Future slots", self.preview_rows)
        layout.addWidget(editor)

        queue_group = QGroupBox("Scheduled publishing queue")
        queue_layout = QVBoxLayout(queue_group)
        row = QHBoxLayout()
        self.refresh_button = QPushButton("Refresh")
        self.enable_button = QPushButton("Enable")
        self.disable_button = QPushButton("Disable")
        self.cancel_button = QPushButton("Cancel selected")
        for button in (self.refresh_button, self.enable_button, self.disable_button, self.cancel_button):
            row.addWidget(button)
        self.rows = QListWidget()
        queue_layout.addLayout(row)
        queue_layout.addWidget(self.rows)
        layout.addWidget(queue_group)

        self.message = QLabel("")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.refresh_button.clicked.connect(self.refresh)
        self.enable_button.clicked.connect(lambda: self._set(True))
        self.disable_button.clicked.connect(lambda: self._set(False))
        self.cancel_button.clicked.connect(self.cancel_selected)
        self.rows.currentRowChanged.connect(lambda _row: self._buttons())
        self.mapping.currentIndexChanged.connect(self._load_policy)
        self.save_policy_button.clicked.connect(self.save_policy)
        self.preview_button.clicked.connect(self.preview)
        self.refresh()

    def _mapping_id(self):
        value = self.mapping.currentData()
        return value if isinstance(value, str) else None

    def _load_mappings(self):
        current = self._mapping_id()
        self.mapping.blockSignals(True)
        self.mapping.clear()
        if self.folder_workflow is not None:
            for item in self.folder_workflow.mappings():
                self.mapping.addItem(f"{item.platform.value}: {item.destination_identity}", item.id)
        index = self.mapping.findData(current)
        self.mapping.setCurrentIndex(index if index >= 0 else (0 if self.mapping.count() else -1))
        self.mapping.blockSignals(False)
        self._load_policy()

    def _load_policy(self):
        mapping_id = self._mapping_id()
        enabled = bool(mapping_id and self.folder_workflow is not None)
        self.save_policy_button.setEnabled(enabled)
        self.preview_button.setEnabled(enabled)
        if not enabled:
            self.preview_rows.clear()
            return
        try:
            policy = self.folder_workflow.schedule_policy(mapping_id)
        except Exception:
            self.message.setText("The selected mapping schedule is unavailable.")
            return
        self.timezone.setText(policy.timezone_name)
        self.slots.setText(", ".join(policy.slots))
        self.execution_mode.setCurrentIndex(max(0, self.execution_mode.findData(policy.execution_mode.value)))
        self.missed_slots.setCurrentIndex(max(0, self.missed_slots.findData(policy.missed_slot_policy)))
        self.preview()

    def _slot_values(self):
        return tuple(value.strip() for value in self.slots.text().split(",") if value.strip())

    def save_policy(self):
        try:
            self.folder_workflow.configure_schedule(
                self._mapping_id(),
                timezone_name=self.timezone.text(),
                slots=self._slot_values(),
                execution_mode=self.execution_mode.currentData(),
                missed_slot_policy=self.missed_slots.currentData(),
            )
        except Exception:
            self.message.setText("Schedule could not be saved. Check the timezone and use 24-hour HH:MM times.")
            return
        self.message.setText("Recurring posting times saved for this folder/account mapping.")
        self.preview()

    def preview(self):
        self.preview_rows.clear()
        if not self._mapping_id() or self.folder_workflow is None:
            return
        try:
            slots = self.folder_workflow.schedule_preview(
                self._mapping_id(), count=self.preview_count.value()
            )
        except Exception:
            self.message.setText("Future posting times could not be calculated.")
            return
        for item in slots:
            self.preview_rows.addItem(item.local_time.strftime("%a %Y-%m-%d %H:%M %Z"))

    def refresh(self):
        self._load_mappings()
        self.rows.clear()
        for item in self.scheduler.repository.list(self.scheduler.workspace_id):
            self.rows.addItem(f"{item.due_at.isoformat()} — {item.state}")
            self.rows.item(self.rows.count() - 1).setData(Qt.ItemDataRole.UserRole, item.id)
        if not self.message.text():
            self.message.setText(self.scheduler.state.message)
        self.enable_button.setEnabled(not self.scheduler.state.is_enabled and not self.scheduler.state.is_shutdown)
        self.disable_button.setEnabled(self.scheduler.state.is_enabled and not self.scheduler.state.is_shutdown)
        self._buttons()

    def _set(self, value):
        self.scheduler.set_enabled(value)
        self.refresh()

    def cancel_selected(self):
        item = self.rows.item(self.rows.currentRow()) if self.rows.currentRow() >= 0 else None
        if item is not None:
            try:
                self.scheduler.cancel(item.data(Qt.ItemDataRole.UserRole))
            except ValueError:
                pass
        self.refresh()

    def _buttons(self):
        item = self.rows.item(self.rows.currentRow()) if self.rows.currentRow() >= 0 else None
        self.cancel_button.setEnabled(bool(item and not self.scheduler.state.is_shutdown))
