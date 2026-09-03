"""Responsive, local-only workflow view for one explicit folder mapping."""
from app.application.folder_workflow import FolderWorkflowError
from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget


class _Signals(QObject):
    done = Signal(object, object)
    progress = Signal(int)


class _Worker(QRunnable):
    def __init__(self, action, with_progress=False): super().__init__(); self.action = action; self.with_progress = with_progress; self.signals = _Signals()
    def run(self):
        try: self.signals.done.emit(self.action(self.signals.progress.emit) if self.with_progress else self.action(), None)
        except FolderWorkflowError as error: self.signals.done.emit(None, str(error))
        except Exception: self.signals.done.emit(None, "The local workflow action could not be completed.")


class FolderWorkflowPage(QWidget):
    def __init__(self, controller):
        super().__init__(); self.controller = controller; self._active = False; self._scheduled_dispatch_active = False
        layout = QVBoxLayout(self); layout.addWidget(QLabel("Folder-to-Publish Workflow"))
        self.mapping = QComboBox(); self.message = QLabel("Select an explicit account and folder mapping."); self.schedule_message = QLabel("Local scheduling is unavailable."); self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(("Video", "Eligibility", "Workflow state", "Safe status"))
        controls = QHBoxLayout(); self.scan_button = QPushButton("Scan Folder"); self.analyze_button = QPushButton("Analyze Selected Video"); self.analyze_all_button = QPushButton("Analyze All New Videos"); self.approve_button = QPushButton("Approve Draft"); self.approve_batch_button = QPushButton("Approve & Prepare Reviewed Batch"); self.render_button = QPushButton("Render Approved Video"); self.schedule_button = QPushButton("Schedule Rendered Video"); self.pilot_button = QPushButton("Prepare Private YouTube Pilot"); self.upload_pilot_button = QPushButton("Upload One Private Pilot"); self.enable_auto_button = QPushButton("Enable Scheduled Private Uploads"); self.enable_public_button = QPushButton("Enable Scheduled Public Publishing"); self.disable_auto_button = QPushButton("Disable Scheduled Publishing"); self.start_button = QPushButton("Continue Approved Workflow"); self.pause_button = QPushButton("Pause"); self.resume_button = QPushButton("Resume"); self.refresh_button = QPushButton("Refresh")
        for button in (self.scan_button, self.analyze_button, self.approve_button, self.render_button, self.schedule_button, self.pilot_button, self.upload_pilot_button, self.start_button, self.pause_button, self.resume_button, self.refresh_button): controls.addWidget(button)
        batch_controls = QHBoxLayout(); batch_controls.addWidget(self.analyze_all_button); batch_controls.addWidget(self.approve_batch_button); batch_controls.addStretch()
        automation_controls = QHBoxLayout(); automation_controls.addWidget(self.enable_auto_button); automation_controls.addWidget(self.enable_public_button); automation_controls.addWidget(self.disable_auto_button); automation_controls.addStretch()
        self.render_status = QLabel("Render: not started")
        self.scheduled_status = QLabel("Schedule: not assigned")
        self.pilot_status = QLabel("YouTube pilot: not prepared")
        self.automatic_status = QLabel("Scheduled YouTube publishing: unavailable")
        self.summary = QTextEdit(); self.hook = QLineEdit(); self.title = QLineEdit(); self.description = QTextEdit(); self.tags = QLineEdit(); self.hashtags = QLineEdit(); self.edit_guidance = QTextEdit()
        review_form = QFormLayout()
        for label, widget in (("Summary", self.summary), ("Hook", self.hook), ("Title", self.title), ("Description", self.description), ("Tags (comma separated)", self.tags), ("Hashtags (comma separated)", self.hashtags), ("Edit guidance", self.edit_guidance)): review_form.addRow(label, widget)
        layout.addWidget(self.mapping); layout.addWidget(self.schedule_message); layout.addLayout(controls); layout.addLayout(batch_controls); layout.addLayout(automation_controls); layout.addWidget(self.table); layout.addLayout(review_form); layout.addWidget(self.render_status); layout.addWidget(self.scheduled_status); layout.addWidget(self.pilot_status); layout.addWidget(self.automatic_status); layout.addWidget(self.message)
        self.mapping.currentIndexChanged.connect(self.refresh); self.table.itemSelectionChanged.connect(self.load_review); self.scan_button.clicked.connect(lambda: self._run(lambda: self.controller.scan(self._mapping_id()))); self.analyze_button.clicked.connect(self.analyze); self.analyze_all_button.clicked.connect(self.analyze_all); self.approve_button.clicked.connect(self.approve); self.approve_batch_button.clicked.connect(self.approve_reviewed_batch); self.render_button.clicked.connect(self.render); self.schedule_button.clicked.connect(self.schedule_rendered); self.pilot_button.clicked.connect(self.prepare_pilot); self.upload_pilot_button.clicked.connect(self.upload_private_pilot); self.enable_auto_button.clicked.connect(self.enable_scheduled_private_uploads); self.enable_public_button.clicked.connect(self.enable_scheduled_public_publishing); self.disable_auto_button.clicked.connect(self.disable_scheduled_private_uploads); self.start_button.clicked.connect(self.start); self.pause_button.clicked.connect(lambda: self._run(lambda: self.controller.pause(self._mapping_id()))); self.resume_button.clicked.connect(lambda: self._run(lambda: self.controller.resume(self._mapping_id()))); self.refresh_button.clicked.connect(self.reload_mappings)
        self._scheduled_timer = QTimer(self); self._scheduled_timer.setInterval(30000); self._scheduled_timer.timeout.connect(self.tick_scheduled_private_uploads); self._scheduled_timer.start(); self.reload_mappings()
        QTimer.singleShot(1000, self.tick_scheduled_private_uploads)
    def _mapping_id(self): return self.mapping.currentData()
    def _is_tiktok(self):
        mapping_id = self._mapping_id()
        return any(item.id == mapping_id and item.platform.value == "tiktok" for item in self.controller.mappings())
    def reload_mappings(self):
        current=self._mapping_id(); self.mapping.blockSignals(True); self.mapping.clear()
        for item in self.controller.mappings(): self.mapping.addItem(f"{item.platform.value}: {item.destination_identity}", item.id)
        self.mapping.setCurrentIndex(max(0, self.mapping.findData(current))); self.mapping.blockSignals(False); self.refresh()
    def refresh(self):
        if not self._mapping_id(): self.table.setRowCount(0); self.start_button.setEnabled(False); return
        try: items=self.controller.refresh(self._mapping_id())
        except Exception: self.message.setText("Workflow status is unavailable."); return
        self.table.setRowCount(len(items)); self.start_button.setEnabled(False); self.analyze_button.setEnabled(bool(items) and not self._active)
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
        self.load_review()
    def _source_id(self):
        row=self.table.currentRow(); item=self.table.item(row,0) if row>=0 else None
        return item.data(256) if item is not None else None
    def _values(self):
        return {"summary": self.summary.toPlainText(), "hook": self.hook.text(), "title": self.title.text(), "description": self.description.toPlainText(), "tags": [value.strip() for value in self.tags.text().split(",") if value.strip()], "hashtags": [value.strip() for value in self.hashtags.text().split(",") if value.strip()], "edit_guidance": self.edit_guidance.toPlainText()}
    def load_review(self):
        source_id = self._source_id()
        review = self.controller.review(self._mapping_id(), source_id) if source_id else None
        draft = review.draft if review else None
        self.summary.setPlainText(draft.summary if draft else ""); self.hook.setText(draft.hook if draft else ""); self.title.setText(draft.title if draft else ""); self.description.setPlainText(draft.description if draft else ""); self.tags.setText(", ".join(draft.tags) if draft else ""); self.hashtags.setText(", ".join(draft.hashtags) if draft else ""); self.edit_guidance.setPlainText(draft.edit_guidance if draft else "")
        self.approve_button.setEnabled(review is not None and not self._active); self.start_button.setEnabled(bool(review and review.approved) and not self._active)
        self.render_button.setEnabled(bool(review and review.approved) and not self._active)
        status = self.controller.render_status(self._mapping_id(), source_id) if source_id else None
        self.render_status.setText("Render: not started" if status is None else f"Render: {status.status} ({status.progress}%)" + (f" — {status.output_path}" if status.status == "completed" else ""))
        scheduled = self.controller.rendered_schedule_status(self._mapping_id(), source_id) if source_id else None
        self.schedule_button.setEnabled(bool(status and status.status == "completed" and scheduled is None) and not self._active)
        self.scheduled_status.setText(
            "Schedule: not assigned"
            if scheduled is None
            else f"Schedule: {scheduled.due_at.isoformat()} — {scheduled.state}"
        )
        pilot = self.controller.youtube_pilot_status(self._mapping_id(), source_id) if source_id else None
        self.pilot_button.setEnabled(bool(scheduled and pilot is None) and not self._active)
        self.pilot_status.setText(
            "YouTube pilot: not prepared"
            if pilot is None
            else f"YouTube pilot: {pilot.upload_status} — private — {pilot.title}"
        )
        readiness = getattr(self.controller, "private_pilot_upload_readiness", None)
        ready, reason = readiness(self._mapping_id(), source_id) if callable(readiness) and source_id else (False, "")
        self.upload_pilot_button.setEnabled(bool(ready) and not self._active)
        self.upload_pilot_button.setToolTip(reason)
        automatic_status = getattr(self.controller, "scheduled_private_upload_status", None)
        automatic = automatic_status(self._mapping_id()) if callable(automatic_status) else None
        automatic_enabled = bool(automatic and automatic.enabled)
        public_enabled = bool(automatic and getattr(automatic, "public_enabled", False))
        if self._is_tiktok():
            self.pilot_button.setEnabled(False)
            self.upload_pilot_button.setEnabled(False)
            self.enable_auto_button.setEnabled(False)
            self.pilot_status.setText("TikTok uses the verified cloud scheduler; no private pilot is required.")
            self.enable_public_button.setText("Enable TikTok Cloud Automation")
            self.automatic_status.setText(
                automatic.message if automatic is not None
                else "TikTok cloud scheduling is unavailable."
            )
        else:
            self.enable_public_button.setText("Enable Scheduled Public Publishing")
            self.automatic_status.setText(
                "Scheduled YouTube publishing: unavailable"
                if automatic is None
                else (
                    "Full folder automation: ON — new videos are analyzed, rendered, assigned a slot, "
                    "and scheduled PUBLIC on YouTube; original source files remain in the main folder."
                    if public_enabled
                    else f"Scheduled private uploads: {automatic.message}"
                )
            )
        self.enable_auto_button.setEnabled(
            bool(pilot and pilot.upload_status == "completed")
            and not automatic_enabled
            and not self._active
        )
        self.enable_public_button.setEnabled(
            bool(source_id)
            and (self._is_tiktok() or bool(pilot and pilot.upload_status == "completed"))
            and not public_enabled
            and not self._active
        )
        self.disable_auto_button.setEnabled(automatic_enabled and not self._active)
    def analyze(self):
        source_id = self._source_id()
        if not source_id: self.message.setText("Select a video first."); return
        self._run(lambda: self.controller.analyze(self._mapping_id(), source_id), self._analysis_done)
    def analyze_all(self):
        self._run(
            lambda: self.controller.analyze_all(self._mapping_id()),
            self._batch_analysis_done,
        )
    def _batch_analysis_done(self, result, error):
        self._active = False; self.scan_button.setEnabled(True)
        self.message.setText(
            error
            or f"Batch analysis completed: {result.analyzed} drafts ready for review; {result.failed} require attention."
        )
        self.refresh()
    def approve(self):
        source_id = self._source_id()
        if not source_id: self.message.setText("Select a video first."); return
        try: self.controller.approve(self._mapping_id(), source_id, self._values())
        except Exception: self.message.setText("Complete every review field before approval."); return
        self.message.setText("Draft approved. No rendering, scheduling, uploading, or publishing was started."); self.load_review()
    def approve_reviewed_batch(self):
        answer = QMessageBox.question(
            self,
            "Approve and prepare all reviewed videos?",
            "This approves every saved draft in this mapping, then renders and assigns posting slots. "
            "Only reviewed videos are included. Remote publishing follows the separately enabled scheduling setting.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.message.setText("Batch approval cancelled.")
            return
        self._run(
            lambda: self.controller.approve_and_prepare_all_reviewed(
                self._mapping_id(), confirmed=True
            ),
            self._batch_prepare_done,
        )
    def _batch_prepare_done(self, result, error):
        self._active = False; self.scan_button.setEnabled(True)
        self.message.setText(
            error
            or (
                f"Batch prepared: {result.approved} approved, {result.rendered} rendered, "
                f"{result.scheduled} scheduled; {result.failed} require attention."
            )
        )
        self.refresh()
    def start(self):
        source_id=self._source_id()
        if source_id is None: self.message.setText("Select a video first."); return
        self._run(lambda: self.controller.start(self._mapping_id(), source_id))
    def render(self):
        source_id=self._source_id()
        if source_id is None: self.message.setText("Select a video first."); return
        self.render_status.setText("Render: starting (0%)")
        self._run(lambda report: self.controller.render_approved(self._mapping_id(), source_id, progress=report), self._render_done, with_progress=True)
    def _render_progress(self, value):
        self.render_status.setText(f"Render: running ({value}%)")
    def _render_done(self, result, error):
        self._active=False; self.scan_button.setEnabled(True)
        self.message.setText(error or "Approved video rendered locally. It is ready for an explicit local schedule; nothing was uploaded or published.")
        self.load_review()
    def schedule_rendered(self):
        source_id = self._source_id()
        if source_id is None:
            self.message.setText("Select a video first.")
            return
        self._run(
            lambda: self.controller.schedule_rendered(self._mapping_id(), source_id),
            self._schedule_done,
        )
    def _schedule_done(self, result, error):
        self._active = False
        self.scan_button.setEnabled(True)
        self.message.setText(
            error
            or "Rendered video assigned to its next local posting time. Nothing was uploaded or published."
        )
        self.load_review()
    def prepare_pilot(self):
        source_id = self._source_id()
        if source_id is None:
            self.message.setText("Select a video first.")
            return
        self._run(
            lambda: self.controller.prepare_youtube_pilot(self._mapping_id(), source_id),
            self._pilot_done,
        )
    def _pilot_done(self, result, error):
        self._active = False
        self.scan_button.setEnabled(True)
        self.message.setText(
            error
            or "Private YouTube pilot prepared. No credential was read and no upload was started."
        )
        self.load_review()
    def upload_private_pilot(self):
        source_id = self._source_id()
        if source_id is None:
            self.message.setText("Select a video first.")
            return
        answer = QMessageBox.question(
            self,
            "Upload one private YouTube pilot?",
            "This uploads exactly this selected video to the mapped YouTube channel as PRIVATE. "
            "It will not upload any other video and will not retry automatically.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.message.setText("Private pilot upload cancelled.")
            return
        self._run(
            lambda: self.controller.upload_private_pilot(
                self._mapping_id(), source_id, confirmed=True
            ),
            self._upload_pilot_done,
        )

    def _upload_pilot_done(self, result, error):
        self._active = False
        self.scan_button.setEnabled(True)
        self.message.setText(
            error
            or "One private YouTube pilot uploaded and verified. No other video was submitted."
        )
        self.load_review()

    def enable_scheduled_private_uploads(self):
        source_id = self._source_id()
        if source_id is None:
            self.message.setText("Select the verified private pilot video first.")
            return
        answer = QMessageBox.question(
            self,
            "Enable scheduled private uploads?",
            "Approved and rendered videos for this exact mapping will upload automatically as PRIVATE at their assigned times while this app and laptop are running. Nothing will be made Public.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.message.setText("Scheduled private uploads remain disabled.")
            return
        self._run(
            lambda: self.controller.enable_scheduled_private_uploads(
                self._mapping_id(), source_id, confirmed=True
            ),
            self._automatic_setting_done,
        )

    def enable_scheduled_public_publishing(self):
        source_id = self._source_id()
        if source_id is None:
            self.message.setText("Select the verified private pilot video first.")
            return
        is_tiktok = self._is_tiktok()
        answer = QMessageBox.question(
            self,
            "Enable TikTok cloud automation?" if is_tiktok else "Enable scheduled PUBLIC publishing?",
            (
                "New videos for this exact TikTok mapping will be analyzed, assigned AI-generated "
                "captions and hashtags, rendered, uploaded privately to R2, and published PUBLICLY "
                "at their assigned times even while this PC is off."
                if is_tiktok else
                "Future approved and scheduled videos for this exact mapping will upload as PRIVATE in advance. "
                "YouTube will then make them PUBLIC automatically at their assigned posting times. "
                "The existing pilot video will remain private."
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.message.setText("Scheduled public publishing remains disabled.")
            return
        self._run(
            lambda: self.controller.enable_scheduled_public_publishing(
                self._mapping_id(), source_id, confirmed=True
            ),
            self._automatic_setting_done,
        )

    def disable_scheduled_private_uploads(self):
        self._run(
            lambda: self.controller.disable_scheduled_private_uploads(
                self._mapping_id()
            ),
            self._automatic_setting_done,
        )

    def _automatic_setting_done(self, result, error):
        self._active = False
        self.scan_button.setEnabled(True)
        self.message.setText(
            error
            or (
                ("TikTok cloud automation enabled for this exact mapping." if self._is_tiktok()
                 else "Scheduled public publishing enabled for this exact mapping.")
                if getattr(result, "public_enabled", False)
                else "Scheduled private uploads enabled for this exact mapping."
                if result.enabled
                else "Scheduled uploads disabled for this mapping."
            )
        )
        self.load_review()

    def tick_scheduled_private_uploads(self):
        if self._active or self._scheduled_dispatch_active:
            return
        status_action = getattr(self.controller, "scheduled_private_upload_status", None)
        enabled = False
        if callable(status_action):
            for mapping in self.controller.mappings():
                try:
                    status = status_action(mapping.id)
                    enabled = enabled or bool(status and status.enabled)
                except Exception:
                    continue
        if not enabled:
            return
        self._scheduled_dispatch_active = True
        worker = _Worker(self.controller.tick_all_folder_autopilots)
        worker.signals.done.connect(self._scheduled_tick_done)
        self._scheduled_worker = worker
        QThreadPool.globalInstance().start(worker)

    def _scheduled_tick_done(self, result, error):
        self._scheduled_dispatch_active = False
        if error:
            self.message.setText(error)
        elif result:
            selected = self._mapping_id()
            relevant = [
                event for event in result
                if getattr(event, "mapping_id", None) == selected
            ]
            if relevant:
                self.message.setText(relevant[-1].message)
        self.refresh()

    def _run(self, action, callback=None, with_progress=False):
        if self._active: return
        self._active=True; self.scan_button.setEnabled(False); self.start_button.setEnabled(False); self.message.setText("Working locally…")
        worker=_Worker(action, with_progress); worker.signals.done.connect(callback or self._done); worker.signals.progress.connect(self._render_progress); self._worker=worker; QThreadPool.globalInstance().start(worker)
    def _analysis_done(self, result, error):
        self._active=False; self.scan_button.setEnabled(True)
        self.message.setText(error or "Local draft ready for editing and approval. The source video is unchanged.")
        self.load_review()
    def _done(self, _result, error):
        self._active=False; self.scan_button.setEnabled(True); self.message.setText(error or "Local workflow updated. No remote publishing was started."); self.refresh()
