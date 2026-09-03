"""One safe local composition path for the Windows desktop application."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.application.composition import ApplicationContainer, compose_application
from app.application.account_connections import AccountConnectionController, ConfiguredPublishingAccount
from app.application.credential_onboarding import CredentialOnboardingService
from app.application.youtube_reconnect import YouTubeOAuthReconnectService
from app.application.meta_reconnect import MetaOAuthReconnectService
from app.application.tiktok_reconnect import TikTokOAuthReconnectService
from app.application.publishing_orchestrator import PublishingOrchestrator
from app.application.publishing_policy import PublishingPreflightService
from app.application.publishing_queue import PublishingQueueService
from app.application.publishing_scheduler import PublishingSchedulerService
from app.application.remote_dispatch_activation import RemoteDispatchActivationService
from app.application.settings import ApplicationSettingsController, LocalApplicationSettingsRepository
from app.config import load_settings
from app.media.probes import FFprobeMetadataProbe, FallbackMediaMetadataProbe, FilesystemMetadataProbe
from app.repositories.editing_projects import EditingProjectRepository
from app.repositories.media_assets import MediaAssetRepository
from app.repositories.publishing_queue import PublishingQueueRepository
from app.repositories.publishing_connections import PublishingAccountConnectionRepository
from app.repositories.publishing_schedules import DesktopPublishingScheduleRepository
from app.repositories.remote_dispatch_activations import RemoteDispatchActivationRepository
from app.services.container import ServiceContainer
from app.services.media_import import MediaImportService
from app.security.publishing_credentials import CredentialReference, NativeWindowsCredentialManagerBackend, WindowsCredentialManagerProvider
from app.storage.backup import LocalBackupService
from app.storage.diagnostics import DiagnosticsService
from app.application.operations import OperationsController
from app.application.ai_engine import AiEngine
from app.application.ollama_provider import OllamaAiProvider
from app.application.services import ChannelProfileService
from app.application.metadata_service import MetadataGenerationService
from app.repositories.channel_profiles import ChannelProfileRepository
from app.repositories.folder_routing import FolderRoutingRepository
from app.repositories.folder_video_reviews import FolderVideoReviewRepository
from app.repositories.approved_review_renders import ApprovedReviewRenderRepository
from app.application.approved_review_renderer import ApprovedReviewRenderService
from app.application.approved_render_scheduling import ApprovedRenderSchedulingService
from app.application.folder_youtube_pilot import FolderYouTubePilotPreparationService
from app.application.folder_private_pilot_upload import (
    FolderPrivatePilotUploadService,
    build_google_private_pilot_transport,
)
from app.application.folder_scheduled_private_uploads import (
    FolderScheduledPrivateUploadService,
)
from app.application.folder_tiktok_cloud import FolderTikTokCloudService
from app.application.folder_mappings import FolderMappingsService
from app.application.folder_scanner import FolderScanService
from app.application.folder_workflow import FolderWorkflowController
from app.application.video_frame_sampling import VideoFrameSampler
from app.application.video_vision_analysis import VideoVisionAnalysisService
from app.scheduler.folder_slots import MappingSlotPlanner
from app.domain.publishing import PublishingAccountReference, PublishingPlatform


class DesktopStartupError(RuntimeError):
    """Safe, actionable failure before the desktop window is constructed."""


@dataclass(frozen=True)
class DesktopRuntime:
    services: ServiceContainer
    application: ApplicationContainer
    workspace_id: str


def build_desktop_runtime(
    *,
    settings_path: Path | None = None,
    root: Path | None = None,
    workspace_id: str | None = None,
    settings_loader=load_settings,
    service_builder=ServiceContainer.build,
    application_composer=compose_application,
) -> DesktopRuntime:
    """Build local-only desktop dependencies without adapter or credential use."""
    try:
        settings = settings_loader(settings_path, root)
        services = service_builder(settings)
        workspace = _workspace(services, workspace_id)
        sessions = services.sessions
        assets = MediaAssetRepository(sessions)
        projects = EditingProjectRepository(sessions)
        importer = MediaImportService(
            assets,
            FilesystemMetadataProbe(),
            settings.workspace_storage_root / workspace.id / "media",
            workspace.id,
        )
        publishing_queue = PublishingQueueService(PublishingQueueRepository(sessions))
        credential_backend = NativeWindowsCredentialManagerBackend()
        credential_provider = WindowsCredentialManagerProvider(credential_backend)
        connection_repository = PublishingAccountConnectionRepository(sessions)
        configured_accounts = []
        for account in services.social_accounts.list(workspace.id):
            try:
                reference = PublishingAccountReference(account.id, PublishingPlatform(account.platform))
            except ValueError:
                continue
            existing = connection_repository.get(workspace.id, account.id)
            muapi_connected = (
                account.platform == "tiktok"
                and account.connection_status == "connected"
                and "MuAPI account" in (account.notes or "")
            )
            configured_accounts.append(ConfiguredPublishingAccount(
                reference, CredentialReference(existing.credential_id if existing else f"desktop-{account.id}", reference),
                account.display_name or account.account_name, account.account_identifier,
                "muapi" if muapi_connected else "",
            ))
        onboarding = CredentialOnboardingService(workspace_id=workspace.id, repository=connection_repository, credentials=credential_provider)
        def create_social_account(platform, display_name, external_identifier, username=None):
            identifier = external_identifier.strip()
            pending_tiktok = platform is PublishingPlatform.TIKTOK and not identifier
            if pending_tiktok:
                identifier = f"pending-tiktok:{uuid4()}"
            if services.accounts.exists_duplicate(workspace.id, platform.value, identifier):
                raise ValueError("This social account is already configured.")
            item = services.accounts.create(
                workspace.id, platform.value, display_name, identifier, username,
            )
            reference = PublishingAccountReference(item.id, platform)
            credential = CredentialReference(f"desktop-{item.id}", reference)
            onboarding.configure(reference, credential.credential_id)
            return ConfiguredPublishingAccount(reference, credential, display_name, "" if pending_tiktok else identifier)
        youtube_reconnect = YouTubeOAuthReconnectService(
            workspace_id=workspace.id, onboarding=onboarding, accounts=services.accounts,
            scopes=settings.youtube_oauth_scopes, callback_port=settings.youtube_oauth_callback_port,
        )
        meta_reconnect = MetaOAuthReconnectService(
            workspace_id=workspace.id, onboarding=onboarding, accounts=services.accounts,
            callback_port=settings.meta_oauth_callback_port,
        )
        tiktok_reconnect = TikTokOAuthReconnectService(
            workspace_id=workspace.id, onboarding=onboarding, accounts=services.accounts,
            callback_port=settings.tiktok_oauth_callback_port,
        )
        def reconnect_account(account, credential_id, configuration):
            if account.platform is PublishingPlatform.YOUTUBE:
                return youtube_reconnect.reconnect(account, credential_id, configuration)
            if account.platform in {PublishingPlatform.FACEBOOK, PublishingPlatform.INSTAGRAM}:
                return meta_reconnect.reconnect(account, credential_id, configuration)
            if account.platform is PublishingPlatform.TIKTOK:
                return tiktok_reconnect.reconnect(account, credential_id, configuration)
            raise ValueError("This platform connection flow is unavailable.")
        connections = AccountConnectionController(
            tuple(configured_accounts), availability=credential_provider, removal=credential_provider,
            adapters={}, onboarding=onboarding, reconnect=reconnect_account, create_account=create_social_account,
        )
        preflight = PublishingPreflightService(
            workspace_id=workspace.id,
            supported_extensions=settings.supported_video_extensions,
            queue=publishing_queue,
            workspace_exists=lambda value: services.workspaces.resolve(value) is not None,
        )
        orchestrator = PublishingOrchestrator(
            publishing_queue,
            resolve_work=None,
            credentials=None,
            adapters={},
            now=lambda: datetime.now(timezone.utc),
            attempt_id=lambda entry: f"desktop-{entry.id}-{entry.attempt_generation}",
            allow_dispatch=False,
        )
        scheduler = PublishingSchedulerService(
            workspace_id=workspace.id, repository=DesktopPublishingScheduleRepository(sessions), queue=publishing_queue,
            now=lambda: datetime.now(timezone.utc), claim_token=lambda: f"desktop-{workspace.id}",
            preflight=lambda _schedule: False,
        )
        # This policy is composed for visible status and a local pause action;
        # it does not bind an adapter or change the offline dispatch default.
        dispatch_activation = RemoteDispatchActivationService(
            repository=RemoteDispatchActivationRepository(sessions), audit=services.audit,
        )
        youtube_account_id = next(
            (account.id for account in services.social_accounts.list(workspace.id) if account.platform == "youtube"), None
        )
        dispatch_state = (
            (lambda: dispatch_activation.state(workspace.id, youtube_account_id))
            if youtube_account_id is not None else None
        )
        pause_dispatch = (
            (lambda: dispatch_activation.pause(workspace.id, youtube_account_id))
            if youtube_account_id is not None else None
        )
        settings_controller = ApplicationSettingsController(
            LocalApplicationSettingsRepository(settings.data_root / "desktop-settings.json")
        )
        feature_overrides = dict(settings.ai.feature_provider_overrides)
        feature_overrides["video_vision_metadata"] = "ollama"
        ai_engine = AiEngine.offline_default(
            default_provider_id=settings.ai.default_provider or "mock",
            feature_provider_overrides=feature_overrides,
            default_temperature=settings.ai.temperature,
            default_max_tokens=settings.ai.max_tokens,
            local_providers=(OllamaAiProvider(
                model=settings.ai.ollama_model,
                text_model=settings.ai.ollama_text_model,
                base_url=settings.ai.ollama_base_url,
                timeout_seconds=settings.ai.ollama_timeout_seconds,
            ),),
        )
        channel_profile_repository = ChannelProfileRepository(sessions)
        channel_profiles = ChannelProfileService(channel_profile_repository, workspace.id)
        metadata_generation = MetadataGenerationService(channel_profile_repository, ai_engine, workspace.id)
        routing_repository = FolderRoutingRepository(sessions)
        folder_mappings = FolderMappingsService(routing_repository, services.social_accounts, channel_profiles, workspace.id, FolderScanService(routing_repository, tuple(settings.supported_video_extensions), FallbackMediaMetadataProbe((FFprobeMetadataProbe(), FilesystemMetadataProbe()))))
        vision_analysis = VideoVisionAnalysisService(ai_engine, VideoFrameSampler())
        review_repository = FolderVideoReviewRepository(sessions)
        approved_renderer = ApprovedReviewRenderService(
            ApprovedReviewRenderRepository(sessions), routing_repository, review_repository,
            settings.workspace_storage_root / workspace.id / "approved-review-renders",
        )
        slot_planner = MappingSlotPlanner(routing_repository, workspace.id)
        render_scheduler = ApprovedRenderSchedulingService(
            workspace_id=workspace.id,
            routing=routing_repository,
            renderer=approved_renderer,
            planner=slot_planner,
            scheduler=scheduler,
        )
        youtube_pilot = FolderYouTubePilotPreparationService(
            workspace_id=workspace.id,
            routing=routing_repository,
            reviews=review_repository,
            renderer=approved_renderer,
            render_scheduler=render_scheduler,
            accounts=services.social_accounts,
            uploads=services.youtube_uploads,
            settings=settings,
        )
        private_pilot_upload = FolderPrivatePilotUploadService(
            workspace_id=workspace.id,
            preparation=youtube_pilot,
            accounts=services.social_accounts,
            connections=connection_repository,
            credentials=credential_provider,
            uploads=services.youtube_uploads,
            transport=build_google_private_pilot_transport(),
        )
        scheduled_private_uploads = FolderScheduledPrivateUploadService(
            workspace_id=workspace.id,
            routing=routing_repository,
            preparation=youtube_pilot,
            uploader=private_pilot_upload,
            render_scheduler=render_scheduler,
            now=lambda: datetime.now(timezone.utc),
        )
        tiktok_cloud = FolderTikTokCloudService(
            workspace_id=workspace.id,
            routing=routing_repository,
            reviews=review_repository,
            renderer=approved_renderer,
            render_scheduler=render_scheduler,
            credential_backend=credential_backend,
        )
        folder_workflow = FolderWorkflowController(
            routing_repository,
            folder_mappings.scanner,
            workspace.id,
            slot_planner=slot_planner,
            vision_analysis=vision_analysis,
            reviews=review_repository,
            approved_renderer=approved_renderer,
            render_scheduler=render_scheduler,
            youtube_pilot=youtube_pilot,
            private_pilot_upload=private_pilot_upload,
            scheduled_private_uploads=scheduled_private_uploads,
            tiktok_cloud=tiktok_cloud,
        )
        database_path = Path(settings.database_url.removeprefix("sqlite:///"))
        operations = OperationsController(
            diagnostics=DiagnosticsService(sessions=sessions, workspace_id=workspace.id, secret_store=None, adapter_states=("all adapters unavailable",)),
            backup=LocalBackupService(database_path=database_path, settings_path=settings.data_root / "desktop-settings.json"),
            workspace_id=workspace.id,
        )
        application = application_composer(
            assets=assets,
            importer=importer,
            workspace_id=workspace.id,
            project_repository=projects,
            settings_controller=settings_controller,
            publishing_queue=publishing_queue,
            publishing_orchestrator=orchestrator,
            publishing_preflight=preflight,
            account_connections=connections,
            publishing_scheduler=scheduler,
            operations=operations,
            dispatch_state=dispatch_state,
            pause_dispatch=pause_dispatch,
            ai_engine=ai_engine,
            channel_profile_repository=channel_profile_repository,
            channel_profiles=channel_profiles,
            metadata_generation=metadata_generation,
            folder_mappings=folder_mappings,
            folder_workflow=folder_workflow,
        )
        return DesktopRuntime(services, application, workspace.id)
    except DesktopStartupError:
        raise
    except Exception as error:
        raise DesktopStartupError(
            "Desktop startup could not initialize local data. Review the local configuration and try again."
        ) from error


def _workspace(services: ServiceContainer, requested: str | None):
    if requested is not None:
        if not isinstance(requested, str) or not requested.strip():
            raise DesktopStartupError("A workspace identifier is required.")
        workspace = services.workspaces.resolve(requested)
        if workspace is None:
            raise DesktopStartupError("The selected workspace is unavailable.")
        return workspace
    choices = tuple(services.workspaces.all())
    if len(choices) == 1:
        return choices[0]
    if not choices:
        # A packaged first launch has no CLI prerequisite.  This local owner and
        # workspace contain no credential or publishing activation state.
        owner = services.users.create("local-owner", "local-owner@localhost", "local-only")
        return services.workspaces.create("My Workspace", "default", owner.id)
    raise DesktopStartupError("Select a workspace before starting the desktop application.")
