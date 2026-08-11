"""Thin Settings-page binding; all settings logic belongs to its controller."""
from PySide6.QtWidgets import QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget

from app.application.settings import MAX_RENDER_CONCURRENCY, MIN_RENDER_CONCURRENCY
from app.domain.editing.exports import PRESETS, OverwritePolicy


class SettingsPage(QWidget):
    def __init__(self, controller, chooser_providers=None):
        super().__init__()
        self.controller = controller
        self.chooser_providers = dict(chooser_providers or {})
        self._refreshing = False
        layout = QVBoxLayout(self); form = QFormLayout()
        self.ffmpeg = QLineEdit(); self.ffprobe = QLineEdit(); self.export_directory = QLineEdit(); self.temporary_directory = QLineEdit()
        self.profile = QComboBox(); self.profile.addItems(tuple(PRESETS))
        self.overwrite = QComboBox(); self.overwrite.addItems(tuple(policy.value for policy in OverwritePolicy))
        self.concurrency = QSpinBox(); self.concurrency.setRange(MIN_RENDER_CONCURRENCY, MAX_RENDER_CONCURRENCY)
        for label, control in (("FFmpeg", self.ffmpeg), ("FFprobe", self.ffprobe), ("Export directory", self.export_directory), ("Temporary directory", self.temporary_directory), ("Default profile", self.profile), ("Overwrite policy", self.overwrite), ("Render concurrency", self.concurrency)): form.addRow(label, control)
        layout.addLayout(form)
        chooser_row = QHBoxLayout(); self.chooser_buttons = {}
        for field, label in (("ffmpeg_executable", "Choose FFmpeg"), ("ffprobe_executable", "Choose FFprobe"), ("default_export_directory", "Choose export directory"), ("temporary_directory", "Choose temporary directory")):
            button = QPushButton(label); button.clicked.connect(lambda _checked=False, value=field: self.choose(value)); chooser_row.addWidget(button); self.chooser_buttons[field] = button
        layout.addLayout(chooser_row)
        action_row = QHBoxLayout(); self.save_button = QPushButton("Save"); self.cancel_button = QPushButton("Cancel"); self.reset_button = QPushButton("Reset")
        for button in (self.save_button, self.cancel_button, self.reset_button): action_row.addWidget(button)
        self.message = QLabel(""); layout.addLayout(action_row); layout.addWidget(self.message); layout.addStretch()
        self.ffmpeg.editingFinished.connect(lambda: self._edit("ffmpeg_executable", self.ffmpeg.text().strip() or None)); self.ffprobe.editingFinished.connect(lambda: self._edit("ffprobe_executable", self.ffprobe.text().strip() or None))
        self.export_directory.editingFinished.connect(lambda: self._edit("default_export_directory", self.export_directory.text())); self.temporary_directory.editingFinished.connect(lambda: self._edit("temporary_directory", self.temporary_directory.text()))
        self.profile.currentTextChanged.connect(lambda value: self._edit("default_export_profile", value)); self.overwrite.currentTextChanged.connect(lambda value: self._edit("overwrite_policy", value)); self.concurrency.valueChanged.connect(lambda value: self._edit("render_concurrency", value))
        self.save_button.clicked.connect(self.save); self.cancel_button.clicked.connect(self.cancel); self.reset_button.clicked.connect(self.reset)
        self.refresh()

    def _edit(self, field, value):
        if not self._refreshing: self._render(self.controller.edit(**{field: value}))

    def _render(self, state):
        self._refreshing = True
        draft = state.draft
        self.ffmpeg.setText("" if draft.ffmpeg_executable is None else str(draft.ffmpeg_executable)); self.ffprobe.setText("" if draft.ffprobe_executable is None else str(draft.ffprobe_executable))
        self.export_directory.setText(str(draft.default_export_directory)); self.temporary_directory.setText(str(draft.temporary_directory))
        self.profile.setCurrentText(draft.default_export_profile); self.overwrite.setCurrentText(draft.overwrite_policy.value); self.concurrency.setValue(draft.render_concurrency)
        self.save_button.setEnabled(state.can_save); self.cancel_button.setEnabled(state.has_unsaved_changes); self.reset_button.setEnabled(state.can_reset)
        for button in self.chooser_buttons.values(): button.setEnabled(state.chooser_enabled)
        self.message.setText(state.message); self._refreshing = False
        return state

    def refresh(self): return self._render(self.controller.load())
    def choose(self, field):
        provider = self.chooser_providers.get(field)
        return self._render(self.controller.choose(field, provider) if provider is not None else self.controller.choose(field, lambda: None))
    def save(self): return self._render(self.controller.save_draft())
    def cancel(self): return self._render(self.controller.cancel())
    def reset(self): return self._render(self.controller.reset())
