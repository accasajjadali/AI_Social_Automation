"""Presentation-only subtitle panel with injected import/export providers."""
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget

class SubtitlePanelPage(QWidget):
    def __init__(self, controller, import_provider=None, export_provider=None, on_changed=None):
        super().__init__(); self.controller=controller; self.import_provider=import_provider; self.export_provider=export_provider; self.on_changed=on_changed; self._refreshing=False
        layout=QVBoxLayout(self); self.title=QLabel("Subtitles"); self.list=QListWidget(); self.empty=QLabel(""); self.message=QLabel("")
        self.previous_button=QPushButton("Previous"); self.next_button=QPushButton("Next"); self.import_button=QPushButton("Import SRT"); self.export_button=QPushButton("Export SRT"); actions=QHBoxLayout()
        for button in (self.previous_button,self.next_button,self.import_button,self.export_button): actions.addWidget(button)
        layout.addWidget(self.title);layout.addLayout(actions);layout.addWidget(self.list);layout.addWidget(self.empty);layout.addWidget(self.message)
        self.list.currentRowChanged.connect(self._select);self.previous_button.clicked.connect(self.previous);self.next_button.clicked.connect(self.next);self.import_button.clicked.connect(self.import_srt);self.export_button.clicked.connect(self.export_srt);self.refresh()
    def refresh(self):
        if self._refreshing:return
        self._refreshing=True; state=self.controller.refresh();self.list.clear()
        for cue in state.cues:
            self.list.addItem(f"{cue.start.numerator}/{cue.start.denominator} - {cue.end.numerator}/{cue.end.denominator}: {cue.text}");self.list.item(self.list.count()-1).setData(256,cue.cue_id)
            if cue.selected:self.list.setCurrentRow(self.list.count()-1)
        self.empty.setText(state.empty_reason or "");self.empty.setVisible(bool(state.empty_reason));self.previous_button.setEnabled(state.can_previous);self.next_button.setEnabled(state.can_next);self.import_button.setEnabled(self.import_provider is not None and state.track_id is not None);self.export_button.setEnabled(self.export_provider is not None and state.track_id is not None);self._refreshing=False
    def _select(self,row):
        if not self._refreshing:self.controller.select(self.list.item(row).data(256) if row>=0 else None);self.refresh()
    def previous(self):self.controller.previous();self.refresh()
    def next(self):self.controller.next();self.refresh()
    def import_srt(self):
        path=self.import_provider() if self.import_provider else None
        if path is None:return
        state=self.controller.replace_from_srt(path);self.message.setText(state.message);self.refresh()
        if not state.message and self.on_changed:self.on_changed()
    def export_srt(self):
        path=self.export_provider() if self.export_provider else None
        if path is None:return
        message=self.controller.export_srt(path);self.message.setText(message)
