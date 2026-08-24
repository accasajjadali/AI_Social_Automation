"""Composition root for CLI and future interfaces."""
from dataclasses import dataclass
from app.config.settings import AppSettings
from app.content.ingestion import ContentIngestor
from app.database.session import create_database, create_session_factory
from app.repositories.assets import AssetRepository
from app.repositories.users import UserRepository
from app.repositories.workspaces import WorkspaceRepository
from app.repositories.projects import ProjectRepository
from app.repositories.social_accounts import SocialAccountRepository
from app.repositories.accounts import AccountRepository
from app.services.accounts import AccountService
from app.auth.service import AuthService
from app.auth.session import LocalSession
from app.repositories.jobs import JobRepository
from app.queueing.service import JobQueueService
from app.repositories.schedules import ScheduleRepository,ScheduleRunRepository
from app.services.schedules import ScheduleService
from app.repositories.credentials import CredentialRepository
from app.security.credentials import CredentialStore
from app.services.youtube import YouTubeConnectionService
from app.repositories.youtube_uploads import YouTubeUploadRepository
from app.services.youtube_uploads import YouTubeUploadService
from app.repositories.facebook_uploads import FacebookUploadRepository
from app.services.facebook_uploads import FacebookUploadService
from app.repositories.instagram_uploads import InstagramUploadRepository
from app.services.instagram_uploads import InstagramUploadService
from app.repositories.tiktok_uploads import TikTokUploadRepository
from app.services.tiktok_uploads import TikTokUploadService
from app.repositories.publish_projects import PublishProjectRepository
from app.repositories.publish_project_items import PublishProjectItemRepository
from app.services.publish_projects import PublishProjectService
from app.platforms.tiktok import TikTokPublishingBoundary
from app.platforms.meta import MetaGraphApiTransport
from app.storage.audit import SqlAuditLog
from app.storage.manifests import ManifestStore


@dataclass
class ServiceContainer:
    settings: AppSettings
    assets: AssetRepository
    ingestor: ContentIngestor
    audit: SqlAuditLog
    users: UserRepository
    workspaces: WorkspaceRepository
    projects: ProjectRepository
    social_accounts: SocialAccountRepository
    accounts: AccountRepository
    account_service: AccountService
    auth: AuthService
    jobs: JobRepository
    queue: JobQueueService
    schedules: ScheduleRepository
    schedule_runs: ScheduleRunRepository
    schedule_service: ScheduleService
    credential_store: CredentialStore
    youtube: YouTubeConnectionService
    youtube_uploads: YouTubeUploadRepository
    youtube_upload_service: YouTubeUploadService
    facebook_uploads: FacebookUploadRepository
    facebook_upload_service: FacebookUploadService
    instagram_uploads: InstagramUploadRepository
    instagram_upload_service: InstagramUploadService
    tiktok_uploads: TikTokUploadRepository
    tiktok_upload_service: TikTokUploadService
    tiktok_boundary: TikTokPublishingBoundary
    publish_projects: PublishProjectRepository
    publish_project_items: PublishProjectItemRepository
    publish_project_service: PublishProjectService
    sessions: object = None

    @classmethod
    def build(cls, settings: AppSettings) -> "ServiceContainer":
        settings.data_root.mkdir(parents=True, exist_ok=True)
        settings.logs_root.mkdir(parents=True, exist_ok=True)
        create_database(settings.database_url)
        sessions = create_session_factory(settings.database_url)
        assets = AssetRepository(sessions); users=UserRepository(sessions); workspaces=WorkspaceRepository(sessions); projects=ProjectRepository(sessions); social_accounts=SocialAccountRepository(sessions); accounts=AccountRepository(sessions)
        audit = SqlAuditLog(sessions)
        manifests=ManifestStore(settings.workspace_storage_root, settings.manifest_version, projects)
        ingestor = ContentIngestor(assets, manifests, audit, settings.workspace_storage_root, settings.supported_video_extensions)
        auth=AuthService(users, LocalSession(settings.session_file), audit); jobs=JobRepository(sessions)
        account_service=AccountService(accounts,workspaces,audit)
        schedules=ScheduleRepository(sessions);runs=ScheduleRunRepository(sessions)
        credentials=CredentialRepository(sessions);store=CredentialStore(settings.credential_key_path,credentials);youtube=YouTubeConnectionService(accounts,workspaces,store,settings)
        uploads=YouTubeUploadRepository(sessions)
        facebook_uploads=FacebookUploadRepository(sessions)
        instagram_uploads=InstagramUploadRepository(sessions)
        tiktok_uploads=TikTokUploadRepository(sessions)
        meta_transport=MetaGraphApiTransport()
        publish_projects=PublishProjectRepository(sessions);publish_project_items=PublishProjectItemRepository(sessions)
        container=cls(settings, assets, ingestor, audit, users, workspaces, projects, social_accounts, accounts, account_service, auth, jobs, None, schedules, runs, None, store, youtube, uploads, None, facebook_uploads, None, instagram_uploads, None, tiktok_uploads, None, TikTokPublishingBoundary(), publish_projects, publish_project_items, None, sessions)
        container.queue=JobQueueService(jobs,container,settings.queue)
        container.schedule_service=ScheduleService(schedules,runs,container)
        container.youtube_upload_service=YouTubeUploadService(uploads,container)
        container.facebook_upload_service=FacebookUploadService(facebook_uploads,container,meta_transport)
        container.instagram_upload_service=InstagramUploadService(instagram_uploads,container,meta_transport)
        container.tiktok_upload_service=TikTokUploadService(tiktok_uploads,container)
        container.publish_project_service=PublishProjectService(sessions,publish_projects,publish_project_items,uploads,facebook_uploads,instagram_uploads,tiktok_uploads,container.queue,jobs)
        return container
