"""Modern, local-only main window with injected page dependencies."""
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QLabel, QListWidget, QMainWindow, QMessageBox, QPushButton, QStackedWidget, QStatusBar, QVBoxLayout, QWidget
from app.application.composition import ApplicationContainer
from app.application.services import DesktopApplicationService
from app.application.media_library import MediaLibraryController
from app.application.imports import BatchImportController
from app.application.import_presenter import ImportPresenter
from app.gui.import_worker import ImportWorkerHandle
from app.gui.media_library import MediaLibraryPage
from app.gui.projects import ProjectsPage
from app.gui.project_dialog import CreateProjectDialog
from app.gui.timeline_editor import TimelineEditorPage
from app.gui.clip_inspector import ClipInspectorPage
from app.gui.subtitle_panel import SubtitlePanelPage
from app.gui.audio_panel import AudioPanelPage
from app.gui.settings import SettingsPage
from app.gui.publishing_queue import PublishingQueuePage
from app.gui.account_connections import AccountConnectionsPage
from app.gui.publishing_schedule import PublishingSchedulePage
from app.gui.operations import OperationsPage
from app.gui.ai_providers import AiProvidersPage
from app.gui.channel_profiles import ChannelProfileChange, ChannelProfilesPage
from app.application.channel_profiles_controller import ChannelProfilesController
from app.gui.metadata_studio import MetadataStudioPage
from app.gui.folder_mappings import FolderMappingsPage
from app.gui.folder_workflow import FolderWorkflowPage

_PAGES = ("Dashboard", "Media Library", "Projects", "Editor", "Accounts", "Accounts & Folder Mappings", "Folder Workflow", "AI Providers", "Channel Profiles", "AI Metadata Studio", "Publishing Queue", "Schedules", "Operations", "Export Queue", "Settings")


class MainWindow(QMainWindow):
    def __init__(self, services: DesktopApplicationService | None = None, *, container: ApplicationContainer | None = None, rename_provider=None, confirm_delete=None):
        super().__init__()
        self.container = container; self.services = container.desktop if container is not None else services or DesktopApplicationService()
        self.rename_provider = rename_provider or self._native_rename
        self.confirm_delete = confirm_delete or self._native_confirm_delete
        self.current_project = None if container is None or container.project_session is None else container.project_session.current_project
        self.setWindowTitle("AI Media Studio"); self.setMinimumSize(1100, 700); self.resize(1400, 900)
        root = QWidget(); layout = QHBoxLayout(root); layout.setContentsMargins(0, 0, 0, 0)
        self.navigation = QListWidget(); self.navigation.addItems(_PAGES); self.navigation.setFixedWidth(210); self.pages = QStackedWidget()
        for name in _PAGES: self.pages.addWidget(self._page(name))
        self.navigation.currentRowChanged.connect(self._select_page); self.navigation.setCurrentRow(0)
        layout.addWidget(self.navigation); layout.addWidget(self.pages, 1); self.setCentralWidget(root); self.setStatusBar(QStatusBar()); self.statusBar().showMessage("Ready")

    def _native_rename(self, current_name):
        name, accepted = QInputDialog.getText(self, "Rename Project", "Project name", text=current_name)
        return name if accepted else None

    def _native_confirm_delete(self):
        return QMessageBox.question(self, "Delete Project", "Delete this local project?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def _project_opened(self, project):
        self.current_project = project
        if self.container is not None and self.container.project_session is not None: self.container.project_session.current_project = project
        if hasattr(self, "timeline_page"): self.timeline_page.refresh()
        if hasattr(self, "inspector_page"): self.inspector_page.refresh()
        if hasattr(self, "subtitle_page"): self.subtitle_page.refresh()
        if hasattr(self, "audio_page"): self.audio_page.refresh()
        self.refresh_dashboard()
        self.statusBar().showMessage(f"Opened {project.name}")
        self.navigation.setCurrentRow(_PAGES.index("Editor"))

    def closeEvent(self, event):
        if hasattr(self, "media_page") and hasattr(self.media_page, "dispose"):
            self.media_page.dispose()
        if self.container is not None and self.container.shutdown is not None:
            self.container.shutdown.shutdown()
        event.accept()

    def _projects_changed(self):
        self.refresh_dashboard()

    def _profiles_changed(self, change: ChannelProfileChange):
        if hasattr(self, "metadata_studio_page"):
            preferred = change.profile_id if change.action == "default_changed" else None
            self.metadata_studio_page.refresh_profiles(preferred)

    def _select_page(self, index):
        self.pages.setCurrentIndex(index)
        if 0 <= index < len(_PAGES) and _PAGES[index] == "AI Metadata Studio" and hasattr(self, "metadata_studio_page"):
            self.metadata_studio_page.refresh_profiles()

    def refresh_dashboard(self):
        if hasattr(self, "dashboard_label"): self.dashboard_label.setText(self._dashboard_text())

    def _dashboard_text(self):
        state = self.container.dashboard.refresh() if self.container is not None and self.container.dashboard is not None else self.services.dashboard()
        renders = getattr(state, "render_counts", ())
        render_text = "\n".join(f"Renders ({status}): {count}" for status, count in renders)
        return f"Media assets: {state.media_count}\nProjects: {state.project_count}" + (f"\n{render_text}" if render_text else "")

    def _page(self, name):
        if name == "Media Library":
            controller = MediaLibraryController(self.services.assets, self.services.workspace_id) if self.services.assets and self.services.workspace_id else None
            page = MediaLibraryPage(controller)
            self.media_page = page
            if self.services.importer:
                def factory(paths): return ImportWorkerHandle(BatchImportController(self.services.importer), paths)
                def completed(state):
                    page.import_finished(state); self.refresh_dashboard()
                presenter = ImportPresenter(page._native_picker, factory, page.import_state_changed, completed, lambda message: page.progress_label.setText(f"Import failed: {message}"))
                page.import_presenter = presenter
            return page
        if name == "Projects" and self.container and self.container.project_list and self.container.project_creation:
            self.projects_page = ProjectsPage(self.container.project_list, self.container.project_creation, lambda controller, completed: CreateProjectDialog(controller, completed, self), self._project_opened, self.rename_provider, self.confirm_delete, self._projects_changed)
            return self.projects_page
        if name == "Editor" and self.container and self.container.timeline_editor:
            self.timeline_page = TimelineEditorPage(self.container.timeline_editor)
            if self.container.clip_inspector:
                self.inspector_page = ClipInspectorPage(self.container.clip_inspector, on_changed=self.timeline_page.refresh)
                self.timeline_page.content_layout.addWidget(self.inspector_page)
            if self.container.subtitle_panel:
                self.subtitle_page = SubtitlePanelPage(self.container.subtitle_panel, on_changed=self.timeline_page.refresh)
                self.timeline_page.content_layout.addWidget(self.subtitle_page)
            if self.container.audio_panel:
                self.audio_page = AudioPanelPage(self.container.audio_panel)
                self.timeline_page.content_layout.addWidget(self.audio_page)
            return self.timeline_page
        if name == "Settings" and self.container and self.container.settings_controller:
            self.settings_page = SettingsPage(self.container.settings_controller)
            return self.settings_page
        if name == "Accounts" and self.container and self.container.account_connections:
            self.accounts_page = AccountConnectionsPage(self.container.account_connections)
            return self.accounts_page
        if name == "Accounts & Folder Mappings" and self.container and self.container.folder_mappings:
            self.folder_mappings_page = FolderMappingsPage(self.container.folder_mappings)
            return self.folder_mappings_page
        if name == "Folder Workflow" and self.container and self.container.folder_workflow:
            self.folder_workflow_page = FolderWorkflowPage(self.container.folder_workflow)
            return self.folder_workflow_page
        if name == "AI Providers" and self.container and self.container.ai_providers:
            self.ai_providers_page = AiProvidersPage(self.container.ai_providers)
            return self.ai_providers_page
        if name == "Channel Profiles" and self.container and self.container.channel_profiles:
            self.channel_profiles_page = ChannelProfilesPage(ChannelProfilesController(self.container.channel_profiles), self._profiles_changed)
            return self.channel_profiles_page
        if name == "AI Metadata Studio" and self.container and self.container.metadata_generation and self.container.channel_profiles:
            self.metadata_studio_page = MetadataStudioPage(self.container.metadata_generation, self.container.channel_profiles)
            return self.metadata_studio_page
        if name == "Publishing Queue" and self.container and self.container.publishing:
            self.publishing_page = PublishingQueuePage(self.container.publishing)
            return self.publishing_page
        if name == "Schedules" and self.container and self.container.publishing_scheduler:
            self.schedule_page = PublishingSchedulePage(self.container.publishing_scheduler, self.container.folder_workflow)
            return self.schedule_page
        if name == "Operations" and self.container and self.container.operations:
            self.operations_page = OperationsPage(self.container.operations)
            return self.operations_page
        page = QWidget(); layout = QVBoxLayout(page); title = QLabel(name); title.setStyleSheet("font-size:28px;font-weight:600;"); layout.addWidget(title)
        if name == "Dashboard":
            self.dashboard_label = QLabel(self._dashboard_text()); layout.addWidget(self.dashboard_label)
            refresh = QPushButton("Refresh dashboard"); refresh.clicked.connect(self.refresh_dashboard); layout.addWidget(refresh)
            button = QPushButton("Import Media"); button.clicked.connect(lambda: self.navigation.setCurrentRow(1)); layout.addWidget(button)
        else: layout.addWidget(QLabel("No items yet. Use the navigation to begin."))
        layout.addStretch(); return page
