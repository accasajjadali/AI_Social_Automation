"""Account connection page with secret-free status-only presentation."""
import json

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from app.domain.publishing import PublishingPlatform


class MetaConnectionDialog(QDialog):
    """Collects Meta application values locally; it never displays them afterward."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Connect Meta account")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Enter values from Meta for Developers. They are used locally for this authorization only."))
        form = QFormLayout()
        self.app_id, self.app_secret, self.configuration_id = QLineEdit(), QLineEdit(), QLineEdit()
        self.app_secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.configuration_id.setPlaceholderText("Optional")
        form.addRow("App ID", self.app_id)
        form.addRow("App Secret", self.app_secret)
        form.addRow("Configuration ID", self.configuration_id)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)

    def configuration(self) -> str:
        return json.dumps({"app_id": self.app_id.text().strip(), "app_secret": self.app_secret.text(),
                           "configuration_id": self.configuration_id.text().strip() or None})


class TikTokConnectionDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("Connect TikTok account")
        layout=QVBoxLayout(self); layout.addWidget(QLabel("Enter values from TikTok for Developers. They remain local."))
        form=QFormLayout(); self.client_key,self.client_secret=QLineEdit(),QLineEdit(); self.client_secret.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Client Key",self.client_key); form.addRow("Client Secret",self.client_secret); layout.addLayout(form)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)
    def configuration(self):
        return json.dumps({"client_key":self.client_key.text().strip(),"client_secret":self.client_secret.text()})


class AddMetaAccountDialog(QDialog):
    """Creates only a secret-free exact Page/Instagram account record."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add Facebook or Instagram account")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Facebook/Instagram require the exact numeric ID. TikTok identifies the account during authorization."))
        form = QFormLayout()
        self.platform, self.display_name, self.identifier, self.username = QComboBox(), QLineEdit(), QLineEdit(), QLineEdit()
        self.platform.addItem("Facebook Page", PublishingPlatform.FACEBOOK.value)
        self.platform.addItem("Instagram professional account", PublishingPlatform.INSTAGRAM.value)
        self.platform.addItem("TikTok account", PublishingPlatform.TIKTOK.value)
        self.identifier.setPlaceholderText("Required for Facebook/Instagram; leave blank for TikTok")
        self.username.setPlaceholderText("Optional")
        form.addRow("Platform", self.platform); form.addRow("Display name", self.display_name)
        form.addRow("Exact account ID", self.identifier); form.addRow("Username", self.username)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)

    def values(self):
        return (PublishingPlatform(self.platform.currentData()), self.display_name.text().strip(),
                self.identifier.text().strip(), self.username.text().strip() or None)


class AccountConnectionsPage(QWidget):
    """Shows safe connection status and starts only explicit user-approved OAuth."""

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.refresh_button, self.add_meta_button = QPushButton("Refresh"), QPushButton("Add Social Account")
        self.connect_button, self.disconnect_button = QPushButton("Connect/Reconnect"), QPushButton("Disconnect")
        for button in (self.refresh_button, self.add_meta_button, self.connect_button, self.disconnect_button): controls.addWidget(button)
        self.accounts, self.status = QListWidget(), QLabel("")
        self.notice = QLabel("Connecting stores credentials only in Windows Credential Manager on this device. It never enables publishing. Publishing remains unavailable until platform approval and explicit publishing gates are complete.")
        layout.addLayout(controls); layout.addWidget(self.accounts); layout.addWidget(self.status); layout.addWidget(self.notice); layout.addStretch()
        self.refresh_button.clicked.connect(self.refresh)
        self.add_meta_button.clicked.connect(self._add_meta)
        self.connect_button.clicked.connect(self._connect)
        self.disconnect_button.clicked.connect(lambda: self._run("disconnect"))
        self.accounts.currentRowChanged.connect(lambda _row: self._buttons())
        self.refresh()

    def refresh(self): return self._render(self.controller.refresh())

    def _add_meta(self):
        dialog = AddMetaAccountDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted: return self._render(self.controller.state)
        platform, display_name, identifier, username = dialog.values()
        return self._render(self.controller.add_social_account(platform, display_name, identifier, username))

    def _connect(self):
        row = self.accounts.currentRow()
        if row < 0: return self.controller.state
        item = self.controller.state.accounts[row]
        platform = item.account.platform
        label = platform.value.title()
        accepted = QMessageBox.question(
            self, f"Connect {label}",
            f"Continue to {label} consent? Credentials stay in Windows Credential Manager on this device. This does not enable publishing.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        ) == QMessageBox.StandardButton.Yes
        if not accepted: return self._render(self.controller.state)
        if platform is PublishingPlatform.YOUTUBE:
            configuration, _ = QFileDialog.getOpenFileName(self, "Select OAuth desktop-client JSON", "", "JSON files (*.json)")
            if not configuration: return self._render(self.controller.state)
        elif platform in {PublishingPlatform.FACEBOOK, PublishingPlatform.INSTAGRAM}:
            dialog = MetaConnectionDialog(self)
            if dialog.exec() != QDialog.DialogCode.Accepted: return self._render(self.controller.state)
            configuration = dialog.configuration()
        elif platform is PublishingPlatform.TIKTOK:
            dialog = TikTokConnectionDialog(self)
            if dialog.exec() != QDialog.DialogCode.Accepted: return self._render(self.controller.state)
            configuration = dialog.configuration()
        else:
            QMessageBox.information(self, "Connection unavailable", "This platform connection flow is not available yet.")
            return self._render(self.controller.state)
        return self._render(self.controller.reconnect(item.account.account_id, configuration))

    def _run(self, action):
        row = self.accounts.currentRow()
        if row >= 0: return self._render(getattr(self.controller, action)(self.accounts.item(row).data(256)))
        return self.controller.state

    def _render(self, state):
        self.accounts.clear()
        for item in state.accounts:
            name = item.display_name or item.external_identifier or item.account.account_id
            suffix = f" ({item.external_identifier})" if item.external_identifier else ""
            self.accounts.addItem(f"{item.account.platform.value}: {name}{suffix} — {item.state}")
            self.accounts.item(self.accounts.count() - 1).setData(256, item.account.account_id)
        self.status.setText(state.message); self._buttons(); return state

    def _buttons(self):
        row = self.accounts.currentRow()
        item = self.controller.state.accounts[row] if 0 <= row < len(self.controller.state.accounts) else None
        supported = item is not None and item.account.platform in {PublishingPlatform.YOUTUBE, PublishingPlatform.FACEBOOK, PublishingPlatform.INSTAGRAM, PublishingPlatform.TIKTOK}
        if item is not None: self.connect_button.setText(f"Connect/Reconnect {item.account.platform.value.title()}")
        else: self.connect_button.setText("Connect/Reconnect")
        self.connect_button.setEnabled(bool(supported and getattr(self.controller, "can_reconnect", False)))
        self.disconnect_button.setEnabled(item is not None)
        self.add_meta_button.setEnabled(bool(getattr(self.controller, "can_add_social", False)))
