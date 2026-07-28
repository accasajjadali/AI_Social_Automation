"""SQLAlchemy persistence schema."""
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class ContentAssetRecord(Base):
    __tablename__ = "content_assets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True, nullable=True)
    project_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("projects.id"), index=True, nullable=True)
    niche: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    ready_path: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    media_type: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(32), default="READY")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(80), index=True)
    subject_id: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    project_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    details_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    slug: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    owner_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class WorkspaceMembership(Base):
    __tablename__ = "workspace_memberships"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_workspace_user"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("workspace_id", "slug", name="uq_workspace_project_slug"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(128))
    slug: Mapped[str] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class SocialAccount(Base):
    __tablename__ = "social_accounts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    platform: Mapped[str] = mapped_column(String(32))
    # Retained for deployed Phase 2.5 SQLite tables; dual-written during Phase 3.
    account_name: Mapped[str] = mapped_column(String(128))
    display_name: Mapped[str] = mapped_column(String(128))
    account_identifier: Mapped[str] = mapped_column(String(255))
    username: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="configured")
    # Retained for deployed Phase 2.5 tables; dual-written with status.
    connection_status: Mapped[str] = mapped_column(String(16), default="configured")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    last_connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_validation_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    channel_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    channel_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    channel_handle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    channel_thumbnail_url: Mapped[str | None] = mapped_column(Text, nullable=True)

class CredentialRecord(Base):
    __tablename__="credential_records"
    id: Mapped[str]=mapped_column(String(36),primary_key=True);social_account_id: Mapped[str]=mapped_column(String(36),ForeignKey("social_accounts.id"),unique=True,index=True);provider: Mapped[str]=mapped_column(String(32));encrypted_credentials: Mapped[str]=mapped_column(Text);scopes: Mapped[str]=mapped_column(Text);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc));last_refreshed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)

class YouTubeUpload(Base):
    __tablename__="youtube_uploads"
    id: Mapped[str]=mapped_column(String(36),primary_key=True);workspace_id: Mapped[str]=mapped_column(String(36),index=True);project_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);social_account_id: Mapped[str]=mapped_column(String(36),index=True);job_id: Mapped[str|None]=mapped_column(String(36),nullable=True);schedule_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);local_video_path: Mapped[str]=mapped_column(Text);local_thumbnail_path: Mapped[str|None]=mapped_column(Text,nullable=True);thumbnail_status: Mapped[str]=mapped_column(String(32),default="not_requested");thumbnail_warning: Mapped[str|None]=mapped_column(Text,nullable=True);playlist_ids_json: Mapped[str]=mapped_column(Text,default="[]");playlist_results_json: Mapped[str]=mapped_column(Text,default="{}");title: Mapped[str]=mapped_column(String(100));description: Mapped[str]=mapped_column(Text,default="");tags_json: Mapped[str]=mapped_column(Text,default="[]");category_id: Mapped[str]=mapped_column(String(16));privacy_status: Mapped[str]=mapped_column(String(16),default="private");upload_status: Mapped[str]=mapped_column(String(32),default="draft");upload_progress: Mapped[int]=mapped_column(Integer,default=0);bytes_uploaded: Mapped[int|None]=mapped_column(Integer,nullable=True);file_size_bytes: Mapped[int]=mapped_column(Integer);attempt_count: Mapped[int]=mapped_column(Integer,default=0);max_attempts: Mapped[int]=mapped_column(Integer,default=3);youtube_video_id: Mapped[str|None]=mapped_column(String(32),nullable=True);youtube_video_url: Mapped[str|None]=mapped_column(Text,nullable=True);youtube_privacy_status: Mapped[str|None]=mapped_column(String(16),nullable=True);safe_error_message: Mapped[str|None]=mapped_column(Text,nullable=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc));completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True);failed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)


class FacebookUpload(Base):
    __tablename__="facebook_uploads"
    id: Mapped[str]=mapped_column(String(36),primary_key=True);workspace_id: Mapped[str]=mapped_column(String(36),index=True);project_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);social_account_id: Mapped[str]=mapped_column(String(36),index=True);job_id: Mapped[str|None]=mapped_column(String(36),nullable=True);schedule_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);local_video_path: Mapped[str]=mapped_column(Text);title: Mapped[str]=mapped_column(String(255),default="");caption: Mapped[str]=mapped_column(Text,default="");upload_status: Mapped[str]=mapped_column(String(32),default="queued");upload_progress: Mapped[int]=mapped_column(Integer,default=0);attempt_count: Mapped[int]=mapped_column(Integer,default=0);max_attempts: Mapped[int]=mapped_column(Integer,default=3);facebook_video_id: Mapped[str|None]=mapped_column(String(128),nullable=True);facebook_url: Mapped[str|None]=mapped_column(Text,nullable=True);safe_error_message: Mapped[str|None]=mapped_column(Text,nullable=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc));completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True);failed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)

class InstagramUpload(Base):
    __tablename__="instagram_uploads"
    id: Mapped[str]=mapped_column(String(36),primary_key=True);workspace_id: Mapped[str]=mapped_column(String(36),index=True);project_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);social_account_id: Mapped[str]=mapped_column(String(36),index=True);job_id: Mapped[str|None]=mapped_column(String(36),nullable=True);schedule_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);local_video_path: Mapped[str]=mapped_column(Text);caption: Mapped[str]=mapped_column(Text,default="");upload_status: Mapped[str]=mapped_column(String(32),default="queued");upload_progress: Mapped[int]=mapped_column(Integer,default=0);attempt_count: Mapped[int]=mapped_column(Integer,default=0);max_attempts: Mapped[int]=mapped_column(Integer,default=3);instagram_media_id: Mapped[str|None]=mapped_column(String(128),nullable=True);instagram_permalink: Mapped[str|None]=mapped_column(Text,nullable=True);safe_error_message: Mapped[str|None]=mapped_column(Text,nullable=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc));completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True);failed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)

class TikTokUpload(Base):
    __tablename__="tiktok_uploads"
    id: Mapped[str]=mapped_column(String(36),primary_key=True);workspace_id: Mapped[str]=mapped_column(String(36),index=True);project_id: Mapped[str|None]=mapped_column(String(36),nullable=True);connected_account_id: Mapped[str]=mapped_column(String(36),index=True);local_file_path: Mapped[str]=mapped_column(Text);caption: Mapped[str]=mapped_column(Text,default="");privacy_level: Mapped[str]=mapped_column(String(32),default="private");allow_comments: Mapped[bool]=mapped_column(Boolean,default=False);allow_duet: Mapped[bool]=mapped_column(Boolean,default=False);allow_stitch: Mapped[bool]=mapped_column(Boolean,default=False);status: Mapped[str]=mapped_column(String(32),default="queued");progress: Mapped[int]=mapped_column(Integer,default=0);attempts: Mapped[int]=mapped_column(Integer,default=0);safe_error: Mapped[str|None]=mapped_column(Text,nullable=True);tiktok_publish_id: Mapped[str|None]=mapped_column(String(128),nullable=True);tiktok_video_id: Mapped[str|None]=mapped_column(String(128),nullable=True);tiktok_share_url: Mapped[str|None]=mapped_column(Text,nullable=True);schedule_id: Mapped[str|None]=mapped_column(String(36),nullable=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
class PublishProject(Base):
    __tablename__="publish_projects"
    id: Mapped[str]=mapped_column(String(36),primary_key=True);workspace_id: Mapped[str]=mapped_column(String(36),index=True);status: Mapped[str]=mapped_column(String(16),default="pending");source_media_path: Mapped[str]=mapped_column(Text);title: Mapped[str|None]=mapped_column(String(255),nullable=True);description: Mapped[str|None]=mapped_column(Text,nullable=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc))

class PublishProjectItem(Base):
    __tablename__="publish_project_items";__table_args__=(UniqueConstraint("publish_project_id","platform","platform_upload_id",name="uq_publish_project_platform_upload"),)
    id: Mapped[str]=mapped_column(String(36),primary_key=True);publish_project_id: Mapped[str]=mapped_column(String(36),ForeignKey("publish_projects.id"),index=True);platform: Mapped[str]=mapped_column(String(16));platform_upload_id: Mapped[str]=mapped_column(String(36));created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))

class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    project_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("projects.id"), nullable=True, index=True)
    content_asset_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("content_assets.id"), nullable=True, index=True)
    created_by_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    job_type: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(16), index=True, default="pending")
    priority: Mapped[int] = mapped_column(Integer, index=True, default=50)
    payload_json: Mapped[str] = mapped_column(Text)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=lambda: datetime.now(timezone.utc))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    locked_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

class Schedule(Base):
    __tablename__="schedules"
    id: Mapped[str]=mapped_column(String(36),primary_key=True)
    workspace_id: Mapped[str]=mapped_column(String(36),ForeignKey("workspaces.id"),index=True)
    project_id: Mapped[str]=mapped_column(String(36),ForeignKey("projects.id"),index=True)
    social_account_id: Mapped[str|None]=mapped_column(String(36),ForeignKey("social_accounts.id"),nullable=True,index=True)
    name: Mapped[str]=mapped_column(String(128)); description: Mapped[str|None]=mapped_column(Text,nullable=True)
    schedule_type: Mapped[str]=mapped_column(String(16)); timezone: Mapped[str]=mapped_column(String(64))
    scheduled_for: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    recurrence_rule: Mapped[str|None]=mapped_column(Text,nullable=True)
    job_type: Mapped[str]=mapped_column(String(64)); job_payload: Mapped[str]=mapped_column(Text); youtube_upload_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True)
    status: Mapped[str]=mapped_column(String(16),default="active"); is_active: Mapped[bool]=mapped_column(Boolean,default=True)
    last_enqueued_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True); next_run_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True,index=True); last_run_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc));created_by_user_id: Mapped[str]=mapped_column(String(36),ForeignKey("users.id"))

class ScheduleRun(Base):
    __tablename__="schedule_runs";__table_args__=(UniqueConstraint("schedule_id","scheduled_occurrence_at",name="uq_schedule_occurrence"),)
    id: Mapped[str]=mapped_column(String(36),primary_key=True);schedule_id: Mapped[str]=mapped_column(String(36),ForeignKey("schedules.id"),index=True);workspace_id: Mapped[str]=mapped_column(String(36),index=True);project_id: Mapped[str]=mapped_column(String(36),index=True);scheduled_occurrence_at: Mapped[datetime]=mapped_column(DateTime(timezone=True));job_id: Mapped[str|None]=mapped_column(String(36),nullable=True);youtube_upload_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);status: Mapped[str]=mapped_column(String(16),default="enqueued");created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
