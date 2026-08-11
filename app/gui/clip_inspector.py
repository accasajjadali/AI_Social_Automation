"""Presentation-only selected clip Inspector with injected exact-input providers."""
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

class ClipInspectorPage(QWidget):
    def __init__(self, controller, move_provider=None, trim_provider=None, on_changed=None):
        super().__init__(); self.controller = controller; self.move_provider = move_provider; self.trim_provider = trim_provider; self.on_changed = on_changed
        layout = QVBoxLayout(self); self.title = QLabel("Clip Inspector"); self.details = QLabel(""); self.message = QLabel(""); self.move_button = QPushButton("Move"); self.trim_button = QPushButton("Trim")
        layout.addWidget(self.title); layout.addWidget(self.details); layout.addWidget(self.move_button); layout.addWidget(self.trim_button); layout.addWidget(self.message)
        self.move_button.clicked.connect(self.move); self.trim_button.clicked.connect(self.trim); self.refresh()
    def refresh(self):
        view = self.controller.view(); self.move_button.setEnabled(view.editable and self.move_provider is not None); self.trim_button.setEnabled(view.editable and self.trim_provider is not None)
        self.details.setText("No clip selected." if not view.editable else f"{view.media_label}\nStart: {view.timeline_start.numerator}/{view.timeline_start.denominator}\nSource: {view.source_in.numerator}/{view.source_in.denominator} - {view.source_out.numerator}/{view.source_out.denominator}")
        self.message.setText(view.message)
    def move(self):
        value = self.move_provider(self.controller.view()) if self.move_provider else None
        if value is None: return
        result = self.controller.move_to(value); self.refresh()
        if not result.message and self.on_changed: self.on_changed()
    def trim(self):
        values = self.trim_provider(self.controller.view()) if self.trim_provider else None
        if values is None: return
        result = self.controller.trim(*values); self.refresh()
        if not result.message and self.on_changed: self.on_changed()
