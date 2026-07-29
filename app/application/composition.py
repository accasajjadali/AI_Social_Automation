"""Single composition root; widgets receive services rather than build dependencies."""
from dataclasses import dataclass
from app.application.projects import ProjectApplicationService, ProjectStore
from app.application.services import DesktopApplicationService
from app.application.projects_controller import ProjectCreationController, ProjectListController
from app.application.timeline_editor import TimelineEditorController
from app.application.clip_inspector import ClipInspectorController
from app.application.subtitle_panel import SubtitlePanelController
from app.application.audio_panel import AudioPanelController
from app.application.dashboard import DashboardController
from app.application.lifecycle import ApplicationShutdownController
@dataclass
class ProjectSession:
    """Presentation-neutral holder for the project currently opened in the editor."""
    current_project: object | None = None
@dataclass
class ApplicationContainer:
    desktop:DesktopApplicationService
    projects:ProjectApplicationService
    project_store:ProjectStore
    project_repository:object|None=None
    project_list:ProjectListController|None=None
    project_creation:ProjectCreationController|None=None
    project_session:ProjectSession|None=None
    timeline_editor:TimelineEditorController|None=None
    clip_inspector:ClipInspectorController|None=None
    subtitle_panel:SubtitlePanelController|None=None
    audio_panel:AudioPanelController|None=None
    settings_controller:object|None=None
    dashboard:DashboardController|None=None
    shutdown:ApplicationShutdownController|None=None
def compose_application(*, assets=None, importer=None, workspace_id:str="", project_repository=None, settings_controller=None, render_queue=None, render_workers=None) -> ApplicationContainer:
    store=ProjectStore()
    project_list=ProjectListController(project_repository,workspace_id) if project_repository else None
    project_creation=ProjectCreationController(project_repository,workspace_id) if project_repository else None
    session=ProjectSession()
    timeline=TimelineEditorController(session,project_repository,workspace_id)
    dashboard=DashboardController(assets=assets, projects=project_repository, render_queue=render_queue, workspace_id=workspace_id)
    if render_queue is not None: dashboard.subscribe_refresh(render_queue)
    shutdown=ApplicationShutdownController(render_workers=render_workers, disposables=(dashboard,))
    return ApplicationContainer(DesktopApplicationService(assets,importer,workspace_id,project_repository),ProjectApplicationService(store),store,project_repository,project_list,project_creation,session,timeline,ClipInspectorController(timeline),SubtitlePanelController(session,project_repository),AudioPanelController(timeline,project_repository),settings_controller,dashboard,shutdown)
