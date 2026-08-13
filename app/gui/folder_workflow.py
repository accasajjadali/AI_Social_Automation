"""Responsive, local-only workflow view for one explicit folder mapping."""
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget


class _Signals(QObject):
    done = Signal(object, object)


class _Worker(QRunnable):
    def __init__(self, action): super().__init__(); self.action = action; self.signals = _Signals()
    def run(self):
        try: self.signals.done.emit(self.action(), None)
        except Exception: self.signals.done.emit(None, "The local workflow action could not be completed.")


class FolderWorkflowPage(QWidget):
    def __init__(self, controller):
        super().__init__(); self.controller = controller; self._active = False
        layout = QVBoxLayout(self); layout.addWidget(QLabel("Folder-to-Publish Workflow"))
        self.mapping = QComboBox(); self.message = QLabel("Select an explicit account and folder mapping."); self.schedule_message = QLabel("Local scheduling is unavailable."); self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(("Video", "Eligibility", "Workflow state", "Safe status"))
        controls = QHBoxLayout(); self.scan_button = QPushButton("Scan Folder"); self.start_button = QPushButton("Start Automatic Processing"); self.pause_button = QPushButton("Pause"); self.resume_button = QPushButton("Resume"); self.refresh_button = QPushButton("Refresh")
        for button in (self.scan_button, self.start_button, self.pause_button, self.resume_button, self.refresh_button): controls.addWidget(button)
        layout.addWidget(self.mapping); layout.addWidget(self.schedule_message); layout.addLayout(controls); layout.addWidget(self.table); layout.addWidget(self.message)
        self.mapping.currentIndexChanged.connect(self.refresh); self.scan_button.clicked.connect(lambda: self._run(lambda: self.controller.scan(self._mapping_id()))); self.start_button.clicked.connect(self.start); self.pause_button.clicked.connect(lambda: self._run(lambda: self.controller.pause(self._mapping_id()))); self.resume_button.clicked.connect(lambda: self._run(lambda: self.controller.resume(self._mapping_id()))); self.refresh_button.clicked.connect(self.reload_mappings); self.reload_mappings()
    def _mapping_id(self): return self.mapping.currentData()
    def reload_mappings(self):
        current=self._mapping_id(); self.mapping.blockSignals(True); self.mapping.clear()
        for item in self.controller.mappings(): self.mapping.addItem(f"{item.platform.value}: {item.destination_identity}", item.id)
        self.mapping.setCurrentIndex(max(0, self.mapping.findData(current))); self.mapping.blockSignals(False); self.refresh()
    def refresh(self):
        if not self._mapping_id(): self.table.setRowCount(0); self.start_button.setEnabled(False); return
        try: items=self.controller.refresh(self._mapping_id())
        except Exception: self.message.setText("Workflow status is unavailable."); return
        self.table.setRowCount(len(items)); self.start_button.setEnabled(bool(items) and not self._active)
        notice = self.controller.schedule_notice(self._mapping_id())
        try:
            preview = self.controller.schedule_preview(self._mapping_id(), count=1)
            next_slot = preview[0].local_time.strftime("%Y-%m-%d %H:%M %Z")
            self.schedule_message.setText(f"{notice} Next slot: {next_slot}.")
        except Exception:
            self.schedule_message.setText(notice)
        for row,item in enumerate(items):
            for col,value in enumerate((item.source_file_id, item.eligibility, item.source_state, item.safe_error or "Ready for local review")):
                cell=QTableWidgetItem(value); cell.setData(256,item.source_file_id) if col==0 else None; self.table.setItem(row,col,cell)
    def start(self):
        row=self.table.currentRow(); item=self.table.item(row,0) if row>=0 else None
        if item is None: self.message.setText("Select a video first."); return
        self._run(lambda: self.controller.start(self._mapping_id(), item.data(256)))
    def _run(self, action):
        if self._active: return
        self._active=True; self.scan_button.setEnabled(False); self.start_button.setEnabled(False); self.message.setText("Working locally…")
        worker=_Worker(action); worker.signals.done.connect(self._done); self._worker=worker; QThreadPool.globalInstance().start(worker)
    def _done(self, _result, error):
        self._active=False; self.scan_button.setEnabled(True); self.message.setText(error or "Local workflow updated. No remote publishing was started."); self.refresh()
