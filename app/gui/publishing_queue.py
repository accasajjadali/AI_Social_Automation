"""Thin publishing-queue page; presentation only."""

from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget


class PublishingQueuePage(QWidget):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.refresh_button = QPushButton("Refresh")
        self.publish_button = QPushButton("Publish")
        self.retry_button = QPushButton("Retry")
        self.cancel_button = QPushButton("Cancel")
        self.pause_dispatch_button = QPushButton("Pause Remote Publishing")
        for button in (self.refresh_button, self.publish_button, self.retry_button, self.cancel_button, self.pause_dispatch_button):
            controls.addWidget(button)
        self.list = QListWidget()
        self.empty = QLabel("No publications queued.")
        self.message = QLabel("")
        self.preflight = QLabel("")
        self.dispatch_status = QLabel("Remote publishing is disabled.")
        layout.addLayout(controls); layout.addWidget(self.dispatch_status); layout.addWidget(self.list); layout.addWidget(self.empty); layout.addWidget(self.preflight); layout.addWidget(self.message)
        self.refresh_button.clicked.connect(self.refresh)
        self.publish_button.clicked.connect(lambda: self._run("publish"))
        self.retry_button.clicked.connect(lambda: self._run("retry"))
        self.cancel_button.clicked.connect(lambda: self._run("cancel"))
        self.pause_dispatch_button.clicked.connect(lambda: self._render(self.controller.pause_remote_dispatch()))
        self.list.currentRowChanged.connect(lambda _row: self._buttons())
        self.refresh()

    def refresh(self):
        return self._render(self.controller.refresh())

    def _run(self, action):
        row = self.list.currentRow()
        if row >= 0:
            self._render(getattr(self.controller, action)(self.list.item(row).data(256)))

    def _render(self, state):
        self.list.clear()
        for item in state.queue_items:
            detail = item.external_publication_id or item.safe_error
            suffix = f" — {detail}" if detail else ""
            self.list.addItem(f"{item.scheduled_publication_id} — {item.status}{suffix}")
            self.list.item(self.list.count() - 1).setData(256, item.entry_id)
            self.list.item(self.list.count() - 1).setData(257, item)
        self.empty.setVisible(not state.queue_items)
        self.message.setText(state.message)
        self.dispatch_status.setText(state.dispatch_status)
        issues = getattr(state.preflight, "issues", ())
        self.preflight.setText("\n".join(issue.message for issue in issues))
        self._buttons()
        return state

    def _buttons(self):
        row = self.list.currentRow()
        item = self.list.item(row).data(257) if row >= 0 else None
        self.publish_button.setEnabled(bool(item and item.can_publish))
        self.retry_button.setEnabled(bool(item and item.can_retry))
        self.cancel_button.setEnabled(bool(item and item.can_cancel))
        self.pause_dispatch_button.setEnabled(getattr(self.controller, "pause_dispatch", None) is not None)
