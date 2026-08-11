"""Metadata Studio presentation layer; generation remains in application services."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QSpinBox, QTextEdit, QVBoxLayout,
    QWidget,
)

from app.application.channel_profiles import ChannelPlatform, ContentType
from app.application.metadata_models import MetadataOutputType, MetadataRequest


@dataclass(frozen=True)
class MetadataStudioInput:
    profile_id: str
    platform: ChannelPlatform
    content_type: ContentType
    topic: str
    source_text: str
    outputs: tuple[MetadataOutputType, ...]
    counts: dict[MetadataOutputType, int]
    tone_override: str
    language_override: str
    cta_override: str
    extra_instructions: str

    def request(self) -> MetadataRequest:
        return MetadataRequest(
            channel_profile_id=self.profile_id,
            topic=self.topic, source_text=self.source_text,
            content_type=self.content_type, platforms=(self.platform,),
            outputs=self.outputs, counts=self.counts,
            tone_override=self.tone_override, language_override=self.language_override,
            cta_override=self.cta_override, extra_instructions=self.extra_instructions,
        )


class _Signals(QObject):
    completed = Signal(int, object)
    failed = Signal(int)


class _GenerationWorker(QRunnable):
    def __init__(self, generation: int, service, request: MetadataRequest) -> None:
        super().__init__()
        self.generation, self.service, self.request = generation, service, request
        self.signals = _Signals()

    def run(self) -> None:
        try:
            self.signals.completed.emit(self.generation, self.service.generate(self.request))
        except Exception:
            self.signals.failed.emit(self.generation)


class MetadataStudioPage(QWidget):
    """Editable, offline-safe metadata workspace with injected service dependencies."""

    def __init__(self, service, profiles, clipboard=None, thread_pool=None) -> None:
        super().__init__()
        self.service, self.profiles = service, profiles
        self.clipboard = clipboard or self._system_clipboard
        self.thread_pool = thread_pool or QThreadPool.globalInstance()
        self._generation = 0
        self._busy = False

        root = QVBoxLayout(self)
        title = QLabel("AI Metadata Studio")
        title.setStyleSheet("font-size: 24px; font-weight: 600;")
        root.addWidget(title)
        self.provider_state = QLabel()
        self.status = QLabel("Ready")
        self.status.setWordWrap(True)
        root.addWidget(self.provider_state)
        root.addWidget(self.status)

        form = QFormLayout()
        self.profile = QComboBox(); form.addRow("Channel Profile", self.profile)
        self.platform = QComboBox(); self.platform.addItems([item.value for item in ChannelPlatform]); form.addRow("Platform", self.platform)
        self.content_type = QComboBox(); self.content_type.addItems([item.value for item in ContentType]); form.addRow("Content type", self.content_type)
        self.topic = QLineEdit(); self.topic.setAccessibleName("Topic"); form.addRow("Topic", self.topic)
        self.source = QTextEdit(); self.source.setAccessibleName("Source text"); self.source.setFixedHeight(80); form.addRow("Source text", self.source)
        self.tone = QLineEdit(); form.addRow("Tone override", self.tone)
        self.language = QLineEdit(); form.addRow("Language override", self.language)
        self.cta = QLineEdit(); form.addRow("CTA override", self.cta)
        self.extra = QTextEdit(); self.extra.setFixedHeight(60); form.addRow("Extra instructions", self.extra)
        root.addLayout(form)

        output_area = QScrollArea(); output_area.setWidgetResizable(True)
        output_widget = QWidget(); output_layout = QGridLayout(output_widget)
        self.output_enabled: dict[MetadataOutputType, QCheckBox] = {}
        self.counts: dict[MetadataOutputType, QSpinBox] = {}
        self.outputs: dict[MetadataOutputType, QTextEdit] = {}
        self.copy_buttons: dict[MetadataOutputType, QPushButton] = {}
        for row, output in enumerate(MetadataOutputType):
            enabled = QCheckBox(output.value.replace("_", " ").title()); enabled.setChecked(output is MetadataOutputType.TITLE)
            count = QSpinBox(); count.setRange(1, 20); count.setValue(1)
            editor = QTextEdit(); editor.setAccessibleName(output.value); editor.setMinimumHeight(55)
            copy = QPushButton("Copy"); copy.clicked.connect(lambda _=False, item=output: self.copy_field(item))
            self.output_enabled[output], self.counts[output], self.outputs[output], self.copy_buttons[output] = enabled, count, editor, copy
            output_layout.addWidget(enabled, row, 0); output_layout.addWidget(count, row, 1); output_layout.addWidget(editor, row, 2); output_layout.addWidget(copy, row, 3)
        output_area.setWidget(output_widget); root.addWidget(output_area, 1)

        controls = QHBoxLayout()
        self.generate_button = QPushButton("Generate"); self.regenerate_button = QPushButton("Regenerate")
        self.cancel_button = QPushButton("Cancel"); self.clear_button = QPushButton("Clear"); self.copy_all_button = QPushButton("Copy All")
        for button in (self.generate_button, self.regenerate_button, self.cancel_button, self.clear_button, self.copy_all_button): controls.addWidget(button)
        root.addLayout(controls)
        self.generate_button.clicked.connect(self.generate); self.regenerate_button.clicked.connect(self.generate)
        self.cancel_button.clicked.connect(self.cancel); self.clear_button.clicked.connect(self.clear); self.copy_all_button.clicked.connect(self.copy_all)
        self.topic.textChanged.connect(lambda _value: self._set_busy(self._busy))
        self.source.textChanged.connect(lambda: self._set_busy(self._busy))
        for enabled in self.output_enabled.values():
            enabled.toggled.connect(lambda _checked: self._set_busy(self._busy))
        self.refresh_provider_state()
        self.refresh_profiles()
        self._set_busy(False)

    def refresh_provider_state(self) -> None:
        engine = getattr(self.service, "engine", None)
        try:
            provider = engine.provider_for("metadata") if engine is not None else None
            self._provider_available = bool(provider and provider.configured and provider.enabled)
            if self._provider_available:
                state = "Available (Offline)" if provider.provider_id == "mock" else "Available"
                self.provider_state.setText(f"Provider: {provider.display_name} — {state}")
            else:
                self.provider_state.setText(f"Provider: {provider.display_name if provider else 'Unavailable'} — Unavailable")
        except Exception:
            self._provider_available = False
            self.provider_state.setText("Provider: Unavailable")

    def _system_clipboard(self, value: str) -> None:
        from PySide6.QtWidgets import QApplication
        if QApplication.clipboard() is not None:
            QApplication.clipboard().setText(value)

    def refresh_profiles(self, preferred_profile_id: str | None = None) -> None:
        self.refresh_provider_state()
        current = self.profile.currentData()
        self.profile.clear()
        listed = tuple(self.profiles.list())
        default = self.profiles.get_default() if hasattr(self.profiles, "get_default") else None
        self._has_profiles = bool(listed)
        for item in listed:
            label = f"{item.name}{' (Default)' if default and item.id == default.id else ''}"
            self.profile.addItem(label, item.id)
        selected_current = False
        if preferred_profile_id:
            index = self.profile.findData(preferred_profile_id)
            if index >= 0:
                self.profile.setCurrentIndex(index)
                selected_current = True
        if not selected_current and current:
            index = self.profile.findData(current)
            if index >= 0:
                self.profile.setCurrentIndex(index)
                selected_current = True
        if not selected_current and default is not None:
            index = self.profile.findData(default.id)
            if index >= 0:
                self.profile.setCurrentIndex(index)
                selected_current = True
        if not selected_current and listed:
            self.profile.setCurrentIndex(0)
        if not listed:
            self.profile.setPlaceholderText("No Channel Profiles available")
            self.status.setText("No Channel Profiles are available. Create one before generating metadata.")
        self._set_busy(self._busy)

    def input_value(self) -> MetadataStudioInput:
        selected = tuple(item for item, enabled in self.output_enabled.items() if enabled.isChecked())
        return MetadataStudioInput(
            profile_id=str(self.profile.currentData() or ""), platform=ChannelPlatform(self.platform.currentText()),
            content_type=ContentType(self.content_type.currentText()), topic=self.topic.text(), source_text=self.source.toPlainText(),
            outputs=selected, counts={item: self.counts[item].value() for item in selected},
            tone_override=self.tone.text(), language_override=self.language.text(), cta_override=self.cta.text(),
            extra_instructions=self.extra.toPlainText(),
        )

    def _set_busy(self, value: bool) -> None:
        self._busy = value
        has_request = bool(self.topic.text().strip() or self.source.toPlainText().strip()) and any(
            enabled.isChecked() for enabled in self.output_enabled.values()
        )
        ready = getattr(self, "_has_profiles", False) and getattr(self, "_provider_available", False) and has_request
        self.generate_button.setEnabled(not value and ready); self.regenerate_button.setEnabled(not value and ready); self.cancel_button.setEnabled(value)

    def generate(self) -> None:
        if self._busy: return
        self.refresh_provider_state()
        if not self._provider_available:
            self.status.setText("Metadata provider is unavailable. Select an available provider and try again.")
            self._set_busy(False)
            return
        try:
            request = self.input_value().request()
        except Exception:
            self.status.setText("Metadata could not be generated. Check the entered request details.")
            return
        self._generation += 1; self._set_busy(True); self.status.setText("Generating metadata…")
        worker = _GenerationWorker(self._generation, self.service, request)
        worker.signals.completed.connect(self._completed); worker.signals.failed.connect(self._failed)
        self.thread_pool.start(worker)

    def cancel(self) -> None:
        if self._busy:
            self._generation += 1
            self._set_busy(False)
            self.status.setText("Metadata generation cancelled.")

    def _completed(self, generation: int, result) -> None:
        if not self._busy or generation != self._generation: return
        for output, values in result.values.items():
            try: self.outputs[MetadataOutputType(output)].setPlainText("\n".join(values))
            except (KeyError, ValueError): continue
        self._set_busy(False); self.status.setText(f"Generated by {result.provider_id}.")

    def _failed(self, generation: int) -> None:
        if not self._busy or generation != self._generation: return
        self._set_busy(False); self.status.setText("Metadata generation failed. Check inputs and provider availability.")

    def clear(self) -> None:
        for field in self.outputs.values(): field.clear()
        self.status.setText("Generated metadata cleared.")

    def copy_field(self, output: MetadataOutputType) -> str:
        value = self.outputs[output].toPlainText()
        self.clipboard(value)
        self.status.setText("Metadata copied." if value else "Nothing to copy.")
        return value

    def copy_all(self) -> str:
        value = "\n\n".join(f"{output.value.replace('_', ' ').title()}:\n{field.toPlainText()}" for output, field in self.outputs.items() if field.toPlainText())
        self.clipboard(value)
        self.status.setText("Metadata copied." if value else "Nothing to copy.")
        return value
