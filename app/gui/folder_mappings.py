"""Accounts & Folder Mappings page; all IDs remain in item data, never labels."""
from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal
from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

class _ScanSignals(QObject):
    completed = Signal(object)
class _ScanWorker(QRunnable):
    def __init__(self, service, mapping_id): super().__init__(); self.service=service; self.mapping_id=mapping_id; self.signals=_ScanSignals()
    def run(self):
        try: self.signals.completed.emit(self.service.scan(self.mapping_id))
        except Exception: self.signals.completed.emit(None)


class FolderMappingsPage(QWidget):
    def __init__(self, service, confirm_retire=None):
        super().__init__(); self.service = service; self.confirm_retire = confirm_retire or self._confirm_retire
        layout = QVBoxLayout(self); layout.addWidget(QLabel("Accounts & Folder Mappings"))
        self.message = QLabel(); self.message.setWordWrap(True); layout.addWidget(self.message)
        self.folder_path = QLineEdit(); self.folder_path.setAccessibleName("Source folder")
        self.pick_folder = QPushButton("Choose Source Folder"); self.add_folder = QPushButton("Add Folder")
        row = QHBoxLayout(); row.addWidget(self.folder_path); row.addWidget(self.pick_folder); row.addWidget(self.add_folder); layout.addLayout(row)
        self.folders = QComboBox(); self.accounts = QComboBox(); self.profiles = QComboBox(); self.schedule = QLineEdit(); self.schedule.setPlaceholderText("Schedule policy, e.g. morning")
        self.editing_preset = QLineEdit(); self.editing_preset.setPlaceholderText("Editing preset, e.g. vertical-short")
        self.configuration = QLineEdit(); self.configuration.setPlaceholderText('Optional extra settings JSON')
        for label, widget in (("Source folder", self.folders), ("Destination account", self.accounts), ("Channel Profile", self.profiles), ("Schedule", self.schedule), ("Editing preset", self.editing_preset), ("Additional mapping settings", self.configuration)):
            layout.addWidget(QLabel(label)); layout.addWidget(widget)
        buttons = QHBoxLayout(); self.create = QPushButton("Create Mapping"); self.scan_button = QPushButton("Scan Selected Mapping"); self.pause_button = QPushButton("Pause"); self.enable_button = QPushButton("Enable"); self.retire_button = QPushButton("Retire"); self.refresh_button = QPushButton("Refresh")
        for button in (self.create, self.scan_button, self.pause_button, self.enable_button, self.retire_button, self.refresh_button): buttons.addWidget(button)
        layout.addLayout(buttons); self.table = QTableWidget(0, 6); self.table.setHorizontalHeaderLabels(("Folder", "Account", "Destination ID", "Profile", "Status", "Next scheduled video")); layout.addWidget(self.table)
        self.pick_folder.clicked.connect(self.choose_folder); self.add_folder.clicked.connect(self.add_source_folder); self.create.clicked.connect(self.create_mapping); self.scan_button.clicked.connect(self.scan); self.pause_button.clicked.connect(lambda: self._set_enabled(False)); self.enable_button.clicked.connect(lambda: self._set_enabled(True)); self.retire_button.clicked.connect(self.retire); self.refresh_button.clicked.connect(self.refresh); self.refresh()

    def _confirm_retire(self): return QMessageBox.question(self, "Retire Mapping", "Stop new work for this mapping? Historical records remain.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes
    def choose_folder(self):
        selected = QFileDialog.getExistingDirectory(self, "Choose Source Folder")
        if selected: self.folder_path.setText(selected)
    def _selected_mapping_id(self):
        row=self.table.currentRow(); item=self.table.item(row, 0) if row >= 0 else None
        value=item.data(Qt.ItemDataRole.UserRole) if item else None
        return value if isinstance(value, str) else None
    def _error(self, text): self.message.setText(text)
    def add_source_folder(self):
        try: self.service.create_folder(self.folder_path.text())
        except Exception: self._error("Source folder could not be added. Check the folder and try again."); return
        self.folder_path.clear(); self.message.setText("Source folder added."); self.refresh()
    def create_mapping(self):
        folder_id=self.folders.currentData(); account_id=self.accounts.currentData(); profile_id=self.profiles.currentData()
        try:
            import json
            config=json.loads(self.configuration.text()) if self.configuration.text().strip() else {}
            if self.schedule.text().strip(): config["schedule"] = self.schedule.text().strip()
            if self.editing_preset.text().strip(): config["editing_preset"] = self.editing_preset.text().strip()
            self.service.create_mapping(folder_id=folder_id, account_id=account_id, channel_profile_id=profile_id, configuration=config)
        except Exception: self._error("Mapping could not be saved. Check the selected folder, account, and settings."); return
        self.configuration.clear(); self.schedule.clear(); self.editing_preset.clear(); self.message.setText("Mapping created."); self.refresh()
    def _set_enabled(self, enabled):
        mapping_id=self._selected_mapping_id()
        if not mapping_id: self._error("Select a mapping first."); return
        try: (self.service.enable if enabled else self.service.pause)(mapping_id)
        except Exception: self._error("Mapping status could not be changed."); return
        self.message.setText("Mapping enabled." if enabled else "Mapping paused."); self.refresh()
    def retire(self):
        mapping_id=self._selected_mapping_id()
        if not mapping_id: self._error("Select a mapping first."); return
        if not self.confirm_retire(): return
        try: self.service.retire(mapping_id)
        except Exception: self._error("Mapping could not be retired."); return
        self.message.setText("Mapping retired. Historical records were retained."); self.refresh()
    def scan(self):
        mapping_id=self._selected_mapping_id()
        if not mapping_id or not self.scan_button.isEnabled(): self._error("Select a mapping first."); return
        self.scan_button.setEnabled(False); self.message.setText("Scanning selected mapping…")
        worker=_ScanWorker(self.service, mapping_id); worker.signals.completed.connect(self._scan_finished); self._scan_worker=worker; QThreadPool.globalInstance().start(worker)
    def _scan_finished(self, result):
        self.message.setText(f"Scan completed: {result.discovered} new, {result.existing} known, {len(result.skipped)} skipped." if result and not result.error else "Scan could not be completed.")
        self.scan_button.setEnabled(True); self.refresh()
    def refresh(self):
        selected=self._selected_mapping_id(); self.folders.clear(); self.accounts.clear(); self.profiles.clear()
        for folder in self.service.folders(): self.folders.addItem(f"{folder.label} — {folder.canonical_path}", folder.id)
        for account in self.service.accounts_for_mapping(): self.accounts.addItem(f"{account.platform}: {account.display_name} ({account.account_identifier})", account.id)
        self.profiles.addItem("No Channel Profile", None)
        for profile in self.service.profiles_for_mapping(): self.profiles.addItem(profile.name, profile.id)
        mappings=self.service.mappings(); accounts={item.id:item for item in self.service.accounts_for_mapping()}; folders={item.id:item for item in self.service.folders()}; profiles={item.id:item for item in self.service.profiles_for_mapping()}
        self.table.setRowCount(len(mappings)); selected_row=-1
        for row, mapping in enumerate(mappings):
            values=(folders.get(mapping.source_folder_id).label if mapping.source_folder_id in folders else "Unavailable folder", accounts.get(mapping.account_id).display_name if mapping.account_id in accounts else "Unavailable account", mapping.destination_identity, profiles.get(mapping.channel_profile_id).name if mapping.channel_profile_id in profiles else "None", "Enabled" if mapping.enabled else "Paused", "Not scheduled")
            for column, value in enumerate(values):
                item=QTableWidgetItem(value)
                if column==0: item.setData(Qt.ItemDataRole.UserRole, mapping.id)
                self.table.setItem(row,column,item)
            if mapping.id==selected: selected_row=row
        if selected_row>=0:self.table.selectRow(selected_row)
