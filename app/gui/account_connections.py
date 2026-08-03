"""Account connection page with secret-free status-only presentation."""
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QListWidget, QMessageBox, QPushButton, QVBoxLayout, QWidget


class AccountConnectionsPage(QWidget):
    """Shows safe connection status; credential entry stays disabled until approved storage exists."""
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.refresh_button, self.connect_button, self.disconnect_button = QPushButton("Refresh"), QPushButton("Connect/Reconnect YouTube"), QPushButton("Disconnect")
        for button in (self.refresh_button, self.connect_button, self.disconnect_button): controls.addWidget(button)
        self.accounts, self.status, self.notice = QListWidget(), QLabel(""), QLabel("Connecting stores credentials only in Windows Credential Manager on this device. It never enables publishing. Reconnect is unavailable until the approved flow is configured.")
        layout.addLayout(controls); layout.addWidget(self.accounts); layout.addWidget(self.status); layout.addWidget(self.notice); layout.addStretch()
        self.refresh_button.clicked.connect(self.refresh)
        self.connect_button.clicked.connect(self._connect)
        self.disconnect_button.clicked.connect(lambda: self._run("disconnect"))
        self.accounts.currentRowChanged.connect(lambda _row: self._buttons())
        self.refresh()

    def refresh(self): return self._render(self.controller.refresh())
    def _connect(self):
        row = self.accounts.currentRow()
        if row < 0:
            return self.controller.state
        accepted = QMessageBox.question(self, "Connect YouTube", "Continue to Google consent? Credentials stay in Windows Credential Manager on this device. This does not enable publishing.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes
        if not accepted:
            return self._render(self.controller.state)
        path, _ = QFileDialog.getOpenFileName(self, "Select OAuth desktop-client JSON", "", "JSON files (*.json)")
        if not path:
            return self._render(self.controller.state)
        return self._render(self.controller.reconnect(self.accounts.item(row).data(256), path))
    def _run(self, action):
        row = self.accounts.currentRow()
        if row >= 0: return self._render(getattr(self.controller, action)(self.accounts.item(row).data(256)))
        return self.controller.state
    def _render(self, state):
        self.accounts.clear()
        for item in state.accounts:
            self.accounts.addItem(f"{item.account.platform.value}: {item.account.account_id} — {item.state}")
            self.accounts.item(self.accounts.count() - 1).setData(256, item.account.account_id)
        self.status.setText(state.message); self._buttons(); return state
    def _buttons(self):
        item = self.accounts.item(self.accounts.currentRow()) if self.accounts.currentRow() >= 0 else None
        self.connect_button.setEnabled(item is not None and bool(getattr(self.controller, "can_reconnect", False)))
        self.disconnect_button.setEnabled(item is not None)
