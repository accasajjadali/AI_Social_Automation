"""Presentation bindings for the repository-backed Media Library."""
from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QProgressBar, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget
from app.application.media_library import MediaLibraryController
from app.application.import_presenter import progress_text
from app.application.imports import summarize_import

class MediaLibraryPage(QWidget):
    def __init__(self, controller: MediaLibraryController | None, import_presenter=None, picker=None):
        super().__init__(); self.controller=controller; self.import_presenter=import_presenter; self.picker=picker or self._native_picker
        layout=QVBoxLayout(self); controls=QHBoxLayout(); self.search=QLineEdit(); self.search.setPlaceholderText("Search media")
        self.media_type=QComboBox(); self.media_type.addItems(["All", "video", "audio", "image"]); self.sort=QComboBox(); self.sort.addItems(["filename", "media_type", "created_at"])
        self.refresh_button=QPushButton("Refresh"); self.import_button=QPushButton("Import Media"); self.cancel_button=QPushButton("Cancel Import"); self.cancel_button.setEnabled(False)
        for widget in (self.search,self.media_type,self.sort,self.refresh_button,self.import_button,self.cancel_button): controls.addWidget(widget)
        layout.addLayout(controls); self.progress=QProgressBar(); self.progress.setVisible(False); self.progress_label=QLabel(""); layout.addWidget(self.progress);layout.addWidget(self.progress_label); self.table=QTableWidget(0,7); self.table.setHorizontalHeaderLabels(["Filename","Type","Duration","Dimensions","Frame rate","Size","Imported"]); layout.addWidget(self.table)
        self.details=QLabel("Select an asset to view details."); self.empty=QLabel("No media assets yet."); layout.addWidget(self.empty); layout.addWidget(self.details)
        self.refresh_button.clicked.connect(self.refresh); self.search.returnPressed.connect(self.refresh); self.media_type.currentIndexChanged.connect(self.refresh); self.sort.currentIndexChanged.connect(self.refresh); self.table.itemSelectionChanged.connect(self._selected); self.import_button.clicked.connect(self._import); self.cancel_button.clicked.connect(self._cancel)
    def _native_picker(self):
        paths,_=QFileDialog.getOpenFileNames(self,"Import Media","","Media files (*.mp4 *.mov *.mkv *.avi *.webm *.mp3 *.wav *.m4a *.jpg *.jpeg *.png *.webp)")
        return paths
    def _import(self):
        if self.import_presenter is None:return
        original=self.import_presenter.picker;self.import_presenter.picker=self.picker
        started=self.import_presenter.choose_and_start();self.import_presenter.picker=original
        if started:self.import_button.setEnabled(False);self.cancel_button.setEnabled(True);self.progress.setVisible(True)
    def _cancel(self):
        if self.import_presenter:self.import_presenter.cancel();self.cancel_button.setEnabled(False)
    def import_state_changed(self,state):
        self.progress_label.setText(progress_text(state));self.progress.setMaximum(max(1,state.total_files));self.progress.setValue(state.completed_count)
    def import_finished(self,state):
        summary=summarize_import(state)
        if summary.refresh_library:self.import_completed(state)
        self.cancel_button.setEnabled(False);self.import_button.setEnabled(True);self.progress_label.setText(summary.message)
    def refresh(self):
        if self.controller is None: self._show(()); return
        media_type=None if self.media_type.currentText()=="All" else self.media_type.currentText()
        self._show(self.controller.refresh(search=self.search.text(),media_type=media_type,sort_by=self.sort.currentText()).assets)
    def _show(self, assets):
        self.table.setRowCount(len(assets)); self.empty.setVisible(not assets)
        for row,asset in enumerate(assets):
            values=(asset.filename,asset.media_type,getattr(asset,"duration_seconds",None),self._dimensions(asset),getattr(asset,"frame_rate",None),getattr(asset,"file_size_bytes",None),getattr(asset,"created_at",None))
            for column,value in enumerate(values): self.table.setItem(row,column,QTableWidgetItem("" if value is None else str(value)))
            self.table.item(row,0).setData(256,asset.id)
    def _dimensions(self,asset):
        return "" if not getattr(asset,"width",None) else f"{asset.width}×{asset.height}"
    def _selected(self):
        items=self.table.selectedItems()
        if not items or self.controller is None:return
        self.controller.select(items[0].data(256)); asset=self.controller.details()
        self.details.setText("" if asset is None else f"{asset.filename}\n{getattr(asset,'canonical_path','')}")
    def import_completed(self, _batch_state):
        """Signal target: reload actual repository data after a batch finishes."""
        selected=self.controller.selected_id if self.controller else None
        self.refresh()
        if selected: self.controller.select(selected)
    def dispose(self):
        if self.import_presenter is not None: self.import_presenter.dispose()
