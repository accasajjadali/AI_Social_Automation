"""Thin operations/support page over the Qt-free operations controller."""
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget
from app.gui.operations_worker import OperationsWorkerHandle


class OperationsPage(QWidget):
    def __init__(self, controller, destination_provider=None, restore_provider=None, confirm_restore=lambda: False):
        super().__init__(); self.controller=controller; self.destination_provider=destination_provider or (lambda: None); self.restore_provider=restore_provider or (lambda: None); self.confirm_restore=confirm_restore
        layout=QVBoxLayout(self); controls=QHBoxLayout()
        self.refresh_button=QPushButton("Refresh status"); self.diagnostics_button=QPushButton("Export diagnostics"); self.backup_button=QPushButton("Create backup"); self.restore_button=QPushButton("Restore backup"); self.cancel_button=QPushButton("Cancel operation")
        for button in (self.refresh_button,self.diagnostics_button,self.backup_button,self.restore_button,self.cancel_button): controls.addWidget(button)
        self.status=QListWidget(); self.failures=QLabel(""); self.message=QLabel(""); self.support=QLabel(controller.support_summary())
        layout.addLayout(controls); layout.addWidget(self.status); layout.addWidget(self.failures); layout.addWidget(self.message); layout.addWidget(self.support); layout.addStretch()
        self.worker=None; self.cancel_button.setEnabled(False)
        self.refresh_button.clicked.connect(self.refresh); self.diagnostics_button.clicked.connect(self.export_diagnostics); self.backup_button.clicked.connect(self.create_backup); self.restore_button.clicked.connect(self.restore); self.cancel_button.clicked.connect(self.cancel)
        self.refresh()
    def refresh(self):
        state=self.controller.refresh(); self.status.clear()
        for label,value,level in state.entries: self.status.addItem(f"{label}: {value} ({level})")
        self.failures.setText("Recent operational failures: " + (", ".join(state.recent_failures) or "none")); return state
    def _result(self,result): self.message.setText(result.message + (f" {result.artifact}" if result.artifact else "")); self.refresh(); return result
    def _start(self, operation):
        if self.worker is not None: return None
        self.worker=OperationsWorkerHandle(operation); self.cancel_button.setEnabled(True); self.message.setText("Local operation in progress.")
        self.worker.completed.connect(self._result); self.worker.finished.connect(self._finished); self.worker.start(); return self.worker
    def _finished(self): self.worker=None; self.cancel_button.setEnabled(False)
    def cancel(self):
        if self.worker is not None: self.worker.cancel(); self.message.setText("Operation cancellation was requested.")
    def export_diagnostics(self):
        destination=self.destination_provider(); return self._start(lambda:self.controller.export_diagnostics(destination)) if destination else self._result(self.controller._failure("diagnostics_cancelled","Diagnostics export was cancelled."))
    def create_backup(self):
        destination=self.destination_provider(); return self._start(lambda:self.controller.create_backup(destination)) if destination else self._result(self.controller._failure("backup_cancelled","Backup was cancelled."))
    def restore(self):
        source=self.restore_provider()
        if not source: return self._result(self.controller._failure("restore_cancelled","Restore was cancelled."))
        validation=self.controller.validate_restore(source)
        if validation.severity=="warning" and self.confirm_restore(): return self._start(lambda:self.controller.restore(source,confirmed=True))
        return self._result(validation)
