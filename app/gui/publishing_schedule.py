"""Status-only schedule page; scheduler lifecycle remains outside Qt."""
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget

class PublishingSchedulePage(QWidget):
    def __init__(self, scheduler):
        super().__init__(); self.scheduler=scheduler; layout=QVBoxLayout(self); row=QHBoxLayout()
        self.refresh_button=QPushButton("Refresh"); self.enable_button=QPushButton("Enable"); self.disable_button=QPushButton("Disable"); self.cancel_button=QPushButton("Cancel selected")
        for button in (self.refresh_button,self.enable_button,self.disable_button,self.cancel_button): row.addWidget(button)
        self.rows=QListWidget(); self.message=QLabel(""); layout.addLayout(row); layout.addWidget(self.rows); layout.addWidget(self.message); layout.addStretch()
        self.refresh_button.clicked.connect(self.refresh); self.enable_button.clicked.connect(lambda:self._set(True)); self.disable_button.clicked.connect(lambda:self._set(False)); self.cancel_button.clicked.connect(self.cancel_selected); self.rows.currentRowChanged.connect(lambda _row:self._buttons()); self.refresh()
    def refresh(self):
        self.rows.clear()
        for item in self.scheduler.repository.list(self.scheduler.workspace_id):
            self.rows.addItem(f"{item.due_at.isoformat()} — {item.state}"); self.rows.item(self.rows.count()-1).setData(256,item.id)
        self.message.setText(self.scheduler.state.message); self.enable_button.setEnabled(not self.scheduler.state.is_enabled and not self.scheduler.state.is_shutdown); self.disable_button.setEnabled(self.scheduler.state.is_enabled and not self.scheduler.state.is_shutdown); self._buttons()
    def _set(self,value): self.scheduler.set_enabled(value); self.refresh()
    def cancel_selected(self):
        item=self.rows.item(self.rows.currentRow()) if self.rows.currentRow()>=0 else None
        if item is not None:
            try: self.scheduler.cancel(item.data(256))
            except ValueError: pass
        self.refresh()
    def _buttons(self):
        item=self.rows.item(self.rows.currentRow()) if self.rows.currentRow()>=0 else None
        self.cancel_button.setEnabled(bool(item and not self.scheduler.state.is_shutdown))
