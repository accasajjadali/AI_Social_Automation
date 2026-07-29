"""Timeline presentation and action binding; command logic stays in the controller."""
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget


class TimelineEditorPage(QWidget):
    def __init__(self, controller, command_providers=None, on_changed=None):
        super().__init__(); self.controller = controller; self.command_providers = command_providers or {}; self.on_changed = on_changed; self._refreshing = False
        layout = QVBoxLayout(self); self.content_layout = layout; self.title = QLabel("Timeline Editor"); self.refresh_button = QPushButton("Refresh Timeline")
        self.undo_button = QPushButton("Undo"); self.redo_button = QPushButton("Redo"); self.lift_button = QPushButton("Lift Clip"); self.ripple_button = QPushButton("Ripple Delete")
        self.add_track_button = QPushButton("Add Track"); self.remove_track_button = QPushButton("Remove Track"); self.add_clip_button = QPushButton("Add Clip"); self.move_clip_button = QPushButton("Move Clip"); self.trim_clip_button = QPushButton("Trim Clip"); self.split_clip_button = QPushButton("Split Clip"); self.duplicate_clip_button = QPushButton("Duplicate Clip"); self.insert_gap_button = QPushButton("Insert Gap")
        actions = QHBoxLayout()
        for button in (self.refresh_button, self.undo_button, self.redo_button, self.add_track_button, self.remove_track_button, self.add_clip_button, self.move_clip_button, self.trim_clip_button, self.split_clip_button, self.duplicate_clip_button, self.insert_gap_button, self.lift_button, self.ripple_button): actions.addWidget(button)
        self.tracks = QListWidget(); self.clips = QListWidget(); self.empty = QLabel("Open a project to view its timeline."); self.playhead = QLabel(""); self.message = QLabel("")
        layout.addWidget(self.title); layout.addLayout(actions); layout.addWidget(self.tracks); layout.addWidget(self.clips); layout.addWidget(self.playhead); layout.addWidget(self.empty); layout.addWidget(self.message)
        self.refresh_button.clicked.connect(self.refresh); self.tracks.currentRowChanged.connect(self._select_track); self.clips.currentRowChanged.connect(self._select_clip)
        self.undo_button.clicked.connect(lambda: self._command(self.controller.undo)); self.redo_button.clicked.connect(lambda: self._command(self.controller.redo))
        self.lift_button.clicked.connect(lambda: self._selected_command(self.controller.lift_clip)); self.ripple_button.clicked.connect(lambda: self._selected_command(self.controller.ripple_delete)); self.refresh()
        self.add_track_button.clicked.connect(lambda: self._provided("add_track", self.controller.add_track))
        self.remove_track_button.clicked.connect(lambda: self._selected_track_command(self.controller.remove_track))
        self.add_clip_button.clicked.connect(lambda: self._provided("add_clip", self.controller.add_clip))
        self.move_clip_button.clicked.connect(lambda: self._provided("move_clip", self.controller.move_clip))
        self.trim_clip_button.clicked.connect(lambda: self._provided("trim_clip", self.controller.trim_clip))
        self.split_clip_button.clicked.connect(lambda: self._provided("split_clip", self.controller.split_clip))
        self.duplicate_clip_button.clicked.connect(lambda: self._provided("duplicate_clip", self.controller.duplicate_clip))
        self.insert_gap_button.clicked.connect(lambda: self._provided("insert_gap", self.controller.insert_gap))

    def refresh(self):
        if self._refreshing: return
        self._refreshing = True; state = self.controller.refresh(); self.tracks.clear(); self.clips.clear()
        for track in state.tracks:
            self.tracks.addItem(f"{track.name} ({track.track_type.value}) - {len(track.clips)} clips"); self.tracks.item(self.tracks.count()-1).setData(256, track.id)
            if track.id == state.selected_track_id: self.tracks.setCurrentRow(self.tracks.count()-1)
        selected = next((track for track in state.tracks if track.id == state.selected_track_id), None)
        for clip in () if selected is None else selected.clips:
            self.clips.addItem(f"{clip.id}: {clip.timeline_start.numerator}/{clip.timeline_start.denominator}"); self.clips.item(self.clips.count()-1).setData(256, clip.id)
            if clip.id == state.selected_clip_id: self.clips.setCurrentRow(self.clips.count()-1)
        self.playhead.setText(f"Playhead: {state.playhead.numerator}/{state.playhead.denominator}"); self.empty.setVisible(state.project is None)
        self.undo_button.setEnabled(state.can_undo); self.redo_button.setEnabled(state.can_redo); selected_clip = state.selected_track_id is not None and state.selected_clip_id is not None
        self.lift_button.setEnabled(selected_clip); self.ripple_button.setEnabled(selected_clip); self._refreshing = False
        self.remove_track_button.setEnabled(state.selected_track_id is not None); self.add_track_button.setEnabled(state.project is not None)
        for button, key in ((self.add_clip_button,"add_clip"),(self.move_clip_button,"move_clip"),(self.trim_clip_button,"trim_clip"),(self.split_clip_button,"split_clip"),(self.duplicate_clip_button,"duplicate_clip"),(self.insert_gap_button,"insert_gap")):
            button.setEnabled(key in self.command_providers and state.project is not None)

    def _select_track(self, row):
        if not self._refreshing and row >= 0: self.controller.select_track(self.tracks.item(row).data(256)); self.refresh()
    def _select_clip(self, row):
        if not self._refreshing and row >= 0: self.controller.select_clip(self.clips.item(row).data(256)); self.refresh()
    def _command(self, command):
        result = command(); self.message.setText(result.message)
        if result.outcome == "success": self.refresh(); self.on_changed and self.on_changed()
    def _selected_command(self, command):
        state = self.controller.refresh()
        if state.selected_track_id and state.selected_clip_id: self._command(lambda: command(state.selected_track_id, state.selected_clip_id))
    def _selected_track_command(self, command):
        state = self.controller.refresh()
        if state.selected_track_id: self._command(lambda: command(state.selected_track_id))
    def _provided(self, name, command):
        provider = self.command_providers.get(name)
        if provider is None: return
        values = provider(self.controller.refresh())
        if values is None: return
        if not isinstance(values, tuple): values = (values,)
        self._command(lambda: command(*values))
