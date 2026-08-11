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
from app.application.publishing_integration import PublishingIntegrationController
from app.application.ai_providers import AiProvidersController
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
    publishing:PublishingIntegrationController|None=None
    account_connections:object|None=None
    publishing_scheduler:object|None=None
    operations:object|None=None
    ai_engine:object|None=None
    ai_providers:AiProvidersController|None=None
    channel_profile_repository:object|None=None
    channel_profiles:object|None=None
    metadata_generation:object|None=None
    folder_mappings:object|None=None
    folder_workflow:object|None=None
def compose_application(*, assets=None, importer=None, workspace_id:str="", project_repository=None, settings_controller=None, render_queue=None, render_workers=None, publishing_queue=None, publishing_orchestrator=None, account_connections=None, post_composer=None, publishing_preflight=None, publishing_scheduler=None, operations=None, dispatch_state=None, pause_dispatch=None, ai_engine=None, channel_profile_repository=None, channel_profiles=None, metadata_generation=None, folder_mappings=None, folder_workflow=None) -> ApplicationContainer:
    store=ProjectStore()
    project_list=ProjectListController(project_repository,workspace_id) if project_repository else None
    project_creation=ProjectCreationController(project_repository,workspace_id) if project_repository else None
    session=ProjectSession()
    timeline=TimelineEditorController(session,project_repository,workspace_id)
    dashboard=DashboardController(assets=assets, projects=project_repository, render_queue=render_queue, workspace_id=workspace_id)
    if render_queue is not None: dashboard.subscribe_refresh(render_queue)
    publishing = None
    if publishing_queue is not None and publishing_orchestrator is not None and workspace_id:
        publishing = PublishingIntegrationController(
            workspace_id=workspace_id,
            queue=publishing_queue,
            orchestrator=publishing_orchestrator,
            accounts=account_connections,
            composer=post_composer,
            preflight=publishing_preflight,
            dispatch_state=dispatch_state,
            pause_dispatch=pause_dispatch,
        )
    shutdown=ApplicationShutdownController(render_workers=render_workers, disposables=tuple(item for item in (dashboard, publishing, publishing_scheduler, operations) if item is not None))
    ai_providers = AiProvidersController(ai_engine) if ai_engine is not None else None
    return ApplicationContainer(DesktopApplicationService(assets,importer,workspace_id,project_repository),ProjectApplicationService(store),store,project_repository,project_list,project_creation,session,timeline,ClipInspectorController(timeline),SubtitlePanelController(session,project_repository),AudioPanelController(timeline,project_repository),settings_controller,dashboard,shutdown,publishing,account_connections,publishing_scheduler,operations,ai_engine,ai_providers,channel_profile_repository,channel_profiles,metadata_generation,folder_mappings,folder_workflow)
