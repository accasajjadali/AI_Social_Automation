"""Presentation-only Audio Panel for the injected shared audio-plan controller."""
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

class AudioPanelPage(QWidget):
    def __init__(self, controller):
        super().__init__();self.controller=controller;layout=QVBoxLayout(self);self.title=QLabel("Audio");self.details=QLabel("");self.empty=QLabel("");layout.addWidget(self.title);layout.addWidget(self.details);layout.addWidget(self.empty);self.refresh()
    def refresh(self):
        state=self.controller.refresh();self.empty.setText(state.empty_reason or "");self.empty.setVisible(bool(state.empty_reason))
        if not state.editable:self.details.setText("");return
        fade="None" if state.plan.fade_in is None else f"{state.plan.fade_in.start.numerator}/{state.plan.fade_in.start.denominator} + {state.plan.fade_in.duration.numerator}/{state.plan.fade_in.duration.denominator}"
        self.details.setText(f"{state.media_label}\nGain: {state.plan.gain_db}\nMuted: {state.plan.muted}\nFade in: {fade}")
