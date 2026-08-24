"""SQLAlchemy persistence schema."""
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class PublishingQueueEntry(Base):
    """Strict Stage 6 publishing queue persistence; no credential payload."""
    __tablename__ = "publishing_queue_entries"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    scheduled_publication_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    attempt_generation: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    safe_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    safe_error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    external_publication_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    __table_args__ = (UniqueConstraint("workspace_id", "scheduled_publication_id", name="uq_publishing_queue_identity"),)

class DesktopPublishingSchedule(Base):
    """Durable secret-free one-time desktop scheduling intent."""
    __tablename__ = "desktop_publishing_schedules"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    scheduled_publication_id: Mapped[str] = mapped_column(String(64), index=True)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    timezone_name: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    claim_token: Mapped[str | None] = mapped_column(String(96), nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    safe_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    __table_args__ = (UniqueConstraint("workspace_id", "scheduled_publication_id", name="uq_desktop_schedule_identity"),)


class RemoteDispatchActivation(Base):
    """Secret-free, per-account remote-dispatch gate; offline by default."""
    __tablename__ = "remote_dispatch_activations"
    __table_args__ = (UniqueConstraint("workspace_id", "platform", "account_id", name="uq_remote_dispatch_account"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    platform: Mapped[str] = mapped_column(String(16), index=True)
    account_id: Mapped[str] = mapped_column(String(36), index=True)
    channel_id: Mapped[str] = mapped_column(String(128))
    mode: Mapped[str] = mapped_column(String(32), default="offline", index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    safe_reason: Mapped[str | None] = mapped_column(String(96), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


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


class ChannelProfileRecord(Base):
    """Workspace-local, secret-free channel writing preferences."""
    __tablename__ = "channel_profiles"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_channel_profile_workspace_name"),)
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    platform: Mapped[str] = mapped_column(String(32), index=True)
    profile_json: Mapped[str] = mapped_column(Text)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class FolderSourceRecord(Base):
    """A workspace-local source folder; it contains no discovered media bytes."""

    __tablename__ = "folder_sources"
    __table_args__ = (UniqueConstraint("workspace_id", "canonical_path", name="uq_folder_source_workspace_path"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    canonical_path: Mapped[str] = mapped_column(Text)
    label: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class FolderAccountMappingRecord(Base):
    """Explicit secret-free routing between one folder and one stable account identity."""

    __tablename__ = "folder_account_mappings"
    __table_args__ = (
        UniqueConstraint("workspace_id", "source_folder_id", "account_id", name="uq_folder_account_mapping"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    source_folder_id: Mapped[str] = mapped_column(String(36), ForeignKey("folder_sources.id"), index=True)
    account_id: Mapped[str] = mapped_column(String(36), ForeignKey("social_accounts.id"), index=True)
    platform: Mapped[str] = mapped_column(String(32), index=True)
    destination_identity: Mapped[str] = mapped_column(String(255), index=True)
    channel_profile_id: Mapped[str | None] = mapped_column(String(128), ForeignKey("channel_profiles.id"), nullable=True, index=True)
    configuration_json: Mapped[str] = mapped_column(Text, default="{}")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class FolderSourceFileRecord(Base):
    """One discovered source fingerprint in exactly one routing mapping."""

    __tablename__ = "folder_source_files"
    __table_args__ = (UniqueConstraint("mapping_id", "source_fingerprint", name="uq_folder_mapping_fingerprint"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    mapping_id: Mapped[str] = mapped_column(String(36), ForeignKey("folder_account_mappings.id"), index=True)
    source_fingerprint: Mapped[str] = mapped_column(String(128), index=True)
    source_path: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(16), default="discovered", index=True)
    remote_post_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    safe_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    probe_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    eligibility: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class FolderAutomationRunRecord(Base):
    """Recoverable local automation run, scoped to a single mapping."""

    __tablename__ = "folder_automation_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    mapping_id: Mapped[str] = mapped_column(String(36), ForeignKey("folder_account_mappings.id"), index=True)
    state: Mapped[str] = mapped_column(String(16), default="created", index=True)
    safe_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class FolderDerivedOutputRecord(Base):
    """A non-secret derived-output lineage record; rendering is implemented later."""

    __tablename__ = "folder_derived_outputs"
    __table_args__ = (UniqueConstraint("mapping_id", "source_file_id", "output_hash", name="uq_folder_output_identity"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    mapping_id: Mapped[str] = mapped_column(String(36), ForeignKey("folder_account_mappings.id"), index=True)
    source_file_id: Mapped[str] = mapped_column(String(36), ForeignKey("folder_source_files.id"), index=True)
    output_path: Mapped[str] = mapped_column(Text)
    output_hash: Mapped[str] = mapped_column(String(128), index=True)
    state: Mapped[str] = mapped_column(String(16), default="planned", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class FolderVideoReviewRecord(Base):
    """Durable editable Ollama draft, isolated to one exact source identity."""
    __tablename__ = "folder_video_reviews"
    __table_args__ = (UniqueConstraint("workspace_id", "mapping_id", "source_file_id", name="uq_folder_video_review_identity"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    mapping_id: Mapped[str] = mapped_column(String(36), ForeignKey("folder_account_mappings.id"), index=True)
    source_file_id: Mapped[str] = mapped_column(String(36), ForeignKey("folder_source_files.id"), index=True)
    source_fingerprint: Mapped[str] = mapped_column(String(128), index=True)
    summary: Mapped[str] = mapped_column(Text); hook: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text); description: Mapped[str] = mapped_column(Text)
    tags_json: Mapped[str] = mapped_column(Text); hashtags_json: Mapped[str] = mapped_column(Text)
    editing_guidance: Mapped[str] = mapped_column(Text)
    approved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class ApprovedReviewRenderRecord(Base):
    __tablename__ = "approved_review_renders"
    __table_args__ = (UniqueConstraint("workspace_id", "mapping_id", "source_file_id", "id", name="uq_approved_review_render_identity"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    mapping_id: Mapped[str] = mapped_column(String(36), ForeignKey("folder_account_mappings.id"), index=True)
    source_file_id: Mapped[str] = mapped_column(String(36), ForeignKey("folder_source_files.id"), index=True)
    source_fingerprint: Mapped[str] = mapped_column(String(128), index=True)
    review_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    plan_json: Mapped[str] = mapped_column(Text)
    output_path: Mapped[str] = mapped_column(Text); output_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(16), index=True); progress: Mapped[int] = mapped_column(Integer, default=0)
    safe_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

class TranscriptRecord(Base):
    __tablename__="transcripts"
    id: Mapped[str]=mapped_column(String(36),primary_key=True); workspace_id: Mapped[str]=mapped_column(String(36),ForeignKey("workspaces.id"),index=True); mapping_id: Mapped[str]=mapped_column(String(36),ForeignKey("folder_account_mappings.id"),index=True); source_file_id: Mapped[str]=mapped_column(String(36),ForeignKey("folder_source_files.id"),index=True); run_id: Mapped[str|None]=mapped_column(String(36),ForeignKey("folder_automation_runs.id"),nullable=True); source_fingerprint: Mapped[str]=mapped_column(String(128),index=True); state: Mapped[str]=mapped_column(String(16),index=True); provider_id: Mapped[str]=mapped_column(String(80)); language: Mapped[str]=mapped_column(String(32)); text: Mapped[str]=mapped_column(Text,default=""); segments_json: Mapped[str]=mapped_column(Text,default="[]"); safe_error_code: Mapped[str|None]=mapped_column(String(64),nullable=True); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc)); updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc))


class ClipProposalRecord(Base):
    __tablename__ = "clip_proposals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    mapping_id: Mapped[str] = mapped_column(String(36), ForeignKey("folder_account_mappings.id"), index=True)
    source_file_id: Mapped[str] = mapped_column(String(36), ForeignKey("folder_source_files.id"), index=True)
    run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("folder_automation_runs.id"), nullable=True)
    transcript_id: Mapped[str] = mapped_column(String(36), ForeignKey("transcripts.id"), index=True)
    source_fingerprint: Mapped[str] = mapped_column(String(128), index=True)
    policy_version: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16), default="active", index=True)
    start_seconds: Mapped[float] = mapped_column(Float)
    end_seconds: Mapped[float] = mapped_column(Float)
    score: Mapped[float] = mapped_column(Float)
    score_components_json: Mapped[str] = mapped_column(Text)
    reasons_json: Mapped[str] = mapped_column(Text)
    transcript_excerpt: Mapped[str] = mapped_column(Text)
    hook_candidate: Mapped[str] = mapped_column(Text)
    warnings_json: Mapped[str] = mapped_column(Text, default="[]")
    rank: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

class RenderAttemptRecord(Base):
    __tablename__="render_attempts"
    id: Mapped[str]=mapped_column(String(36),primary_key=True); workspace_id: Mapped[str]=mapped_column(String(36),ForeignKey("workspaces.id"),index=True); mapping_id: Mapped[str]=mapped_column(String(36),ForeignKey("folder_account_mappings.id"),index=True); source_file_id: Mapped[str]=mapped_column(String(36),ForeignKey("folder_source_files.id"),index=True); run_id: Mapped[str|None]=mapped_column(String(36),ForeignKey("folder_automation_runs.id"),nullable=True); proposal_id: Mapped[str|None]=mapped_column(String(36),ForeignKey("clip_proposals.id"),nullable=True); edit_plan_id: Mapped[str]=mapped_column(String(64),index=True); source_fingerprint: Mapped[str]=mapped_column(String(128)); attempt_number: Mapped[int]=mapped_column(Integer); state: Mapped[str]=mapped_column(String(16),index=True); progress: Mapped[int]=mapped_column(Integer,default=0); tool_version: Mapped[str|None]=mapped_column(String(160),nullable=True); partial_identity: Mapped[str|None]=mapped_column(String(128),nullable=True); final_path: Mapped[str|None]=mapped_column(Text,nullable=True); output_hash: Mapped[str|None]=mapped_column(String(128),nullable=True); probe_json: Mapped[str|None]=mapped_column(Text,nullable=True); warnings_json: Mapped[str]=mapped_column(Text,default="[]"); safe_error_code: Mapped[str|None]=mapped_column(String(64),nullable=True); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc))
class SubtitleArtifactRecord(Base):
    __tablename__='subtitle_artifacts'
    id: Mapped[str]=mapped_column(String(36),primary_key=True);workspace_id: Mapped[str]=mapped_column(String(36),ForeignKey('workspaces.id'),index=True);mapping_id: Mapped[str]=mapped_column(String(36),ForeignKey('folder_account_mappings.id'),index=True);source_file_id: Mapped[str]=mapped_column(String(36),ForeignKey('folder_source_files.id'),index=True);render_attempt_id: Mapped[str|None]=mapped_column(String(36),ForeignKey('render_attempts.id'),nullable=True);transcript_id: Mapped[str|None]=mapped_column(String(36),ForeignKey('transcripts.id'),nullable=True);proposal_id: Mapped[str|None]=mapped_column(String(36),ForeignKey('clip_proposals.id'),nullable=True);edit_plan_id: Mapped[str|None]=mapped_column(String(64),nullable=True);source_fingerprint: Mapped[str]=mapped_column(String(128));mode: Mapped[str]=mapped_column(String(16));format: Mapped[str]=mapped_column(String(16));policy_version: Mapped[str]=mapped_column(String(64));state: Mapped[str]=mapped_column(String(16),index=True);artifact_path: Mapped[str|None]=mapped_column(Text,nullable=True);content_hash: Mapped[str|None]=mapped_column(String(128),nullable=True);warnings_json: Mapped[str]=mapped_column(Text,default='[]');safe_error_code: Mapped[str|None]=mapped_column(String(64),nullable=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc))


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

class PublishingAccountConnection(Base):
    """Secret-free desktop connection metadata.

    Credential bytes deliberately remain in an injected store and are never a
    column on this table.  The account foreign key also makes cleanup explicit
    when an account is removed through a future account-management workflow.
    """
    __tablename__ = "publishing_account_connections"
    account_id: Mapped[str] = mapped_column(String(36), ForeignKey("social_accounts.id", ondelete="CASCADE"), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), index=True)
    platform: Mapped[str] = mapped_column(String(16))
    credential_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    state: Mapped[str] = mapped_column(String(16), default="configured")
    safe_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class YouTubePilotEvidence(Base):
    """Secret-free, local audit record for a controlled YouTube pilot.

    This deliberately records only identifiers and approval/readiness states.
    It is not an execution switch and cannot contain credential material.
    """
    __tablename__ = "youtube_pilot_evidence"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), index=True)
    social_account_id: Mapped[str] = mapped_column(String(36), index=True)
    legacy_upload_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    youtube_video_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    privacy_status: Mapped[str] = mapped_column(String(16))
    channel_id: Mapped[str] = mapped_column(String(128))
    channel_verification: Mapped[str] = mapped_column(String(32), default="historical")
    privacy_verification: Mapped[str] = mapped_column(String(32), default="historical")
    authorization_state: Mapped[str] = mapped_column(String(32), default="pending")
    final_confirmation: Mapped[bool] = mapped_column(Boolean, default=False)
    test_channel_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    test_media_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    kill_switch_active: Mapped[bool] = mapped_column(Boolean, default=True)
    credential_readiness: Mapped[str] = mapped_column(String(32), default="unavailable")
    governance_readiness: Mapped[str] = mapped_column(String(32), default="pending")
    transport_readiness: Mapped[str] = mapped_column(String(32), default="disabled")
    recovery_outcome: Mapped[str] = mapped_column(String(48), default="not_required")
    approved_media_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    one_file_only: Mapped[bool] = mapped_column(Boolean, default=True)
    private_only: Mapped[bool] = mapped_column(Boolean, default=True)
    scheduling_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    batch_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    retry_after_ambiguous_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    pilot_transport_configured: Mapped[bool] = mapped_column(Boolean, default=False)
    pilot_execution_state: Mapped[str] = mapped_column(String(32), default="not_started")
    pilot_attempt_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pilot_video_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    pilot_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    safe_audit_code: Mapped[str] = mapped_column(String(64), default="legacy_imported")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

class YouTubeUpload(Base):
    __tablename__="youtube_uploads"
    id: Mapped[str]=mapped_column(String(36),primary_key=True);workspace_id: Mapped[str]=mapped_column(String(36),index=True);project_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);social_account_id: Mapped[str]=mapped_column(String(36),index=True);job_id: Mapped[str|None]=mapped_column(String(36),nullable=True);schedule_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);local_video_path: Mapped[str]=mapped_column(Text);local_thumbnail_path: Mapped[str|None]=mapped_column(Text,nullable=True);thumbnail_status: Mapped[str]=mapped_column(String(32),default="not_requested");thumbnail_warning: Mapped[str|None]=mapped_column(Text,nullable=True);playlist_ids_json: Mapped[str]=mapped_column(Text,default="[]");playlist_results_json: Mapped[str]=mapped_column(Text,default="{}");title: Mapped[str]=mapped_column(String(100));description: Mapped[str]=mapped_column(Text,default="");tags_json: Mapped[str]=mapped_column(Text,default="[]");category_id: Mapped[str]=mapped_column(String(16));privacy_status: Mapped[str]=mapped_column(String(16),default="private");made_for_kids: Mapped[bool]=mapped_column(Boolean,default=False);upload_status: Mapped[str]=mapped_column(String(32),default="draft");upload_progress: Mapped[int]=mapped_column(Integer,default=0);bytes_uploaded: Mapped[int|None]=mapped_column(Integer,nullable=True);file_size_bytes: Mapped[int]=mapped_column(Integer);attempt_count: Mapped[int]=mapped_column(Integer,default=0);max_attempts: Mapped[int]=mapped_column(Integer,default=3);youtube_video_id: Mapped[str|None]=mapped_column(String(32),nullable=True);youtube_video_url: Mapped[str|None]=mapped_column(Text,nullable=True);youtube_privacy_status: Mapped[str|None]=mapped_column(String(16),nullable=True);safe_error_message: Mapped[str|None]=mapped_column(Text,nullable=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc));completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True);failed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)


class FacebookUpload(Base):
    __tablename__="facebook_uploads"
    id: Mapped[str]=mapped_column(String(36),primary_key=True);workspace_id: Mapped[str]=mapped_column(String(36),index=True);project_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);social_account_id: Mapped[str]=mapped_column(String(36),index=True);job_id: Mapped[str|None]=mapped_column(String(36),nullable=True);schedule_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);local_video_path: Mapped[str]=mapped_column(Text);title: Mapped[str]=mapped_column(String(255),default="");caption: Mapped[str]=mapped_column(Text,default="");upload_status: Mapped[str]=mapped_column(String(32),default="queued");upload_progress: Mapped[int]=mapped_column(Integer,default=0);attempt_count: Mapped[int]=mapped_column(Integer,default=0);max_attempts: Mapped[int]=mapped_column(Integer,default=3);facebook_video_id: Mapped[str|None]=mapped_column(String(128),nullable=True);facebook_url: Mapped[str|None]=mapped_column(Text,nullable=True);safe_error_message: Mapped[str|None]=mapped_column(Text,nullable=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc));completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True);failed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)

class InstagramUpload(Base):
    __tablename__="instagram_uploads"
    id: Mapped[str]=mapped_column(String(36),primary_key=True);workspace_id: Mapped[str]=mapped_column(String(36),index=True);project_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);social_account_id: Mapped[str]=mapped_column(String(36),index=True);job_id: Mapped[str|None]=mapped_column(String(36),nullable=True);schedule_id: Mapped[str|None]=mapped_column(String(36),nullable=True,index=True);local_video_path: Mapped[str]=mapped_column(Text);caption: Mapped[str]=mapped_column(Text,default="");upload_status: Mapped[str]=mapped_column(String(32),default="queued");upload_progress: Mapped[int]=mapped_column(Integer,default=0);attempt_count: Mapped[int]=mapped_column(Integer,default=0);max_attempts: Mapped[int]=mapped_column(Integer,default=3);instagram_media_id: Mapped[str|None]=mapped_column(String(128),nullable=True);instagram_permalink: Mapped[str|None]=mapped_column(Text,nullable=True);safe_error_message: Mapped[str|None]=mapped_column(Text,nullable=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc));completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True);failed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)

class TikTokUpload(Base):
    __tablename__="tiktok_uploads"
    id: Mapped[str]=mapped_column(String(36),primary_key=True);workspace_id: Mapped[str]=mapped_column(String(36),index=True);project_id: Mapped[str|None]=mapped_column(String(36),nullable=True);connected_account_id: Mapped[str]=mapped_column(String(36),index=True);local_file_path: Mapped[str]=mapped_column(Text);caption: Mapped[str]=mapped_column(Text,default="");privacy_level: Mapped[str]=mapped_column(String(32),default="private");allow_comments: Mapped[bool]=mapped_column(Boolean,default=False);allow_duet: Mapped[bool]=mapped_column(Boolean,default=False);allow_stitch: Mapped[bool]=mapped_column(Boolean,default=False);user_confirmed: Mapped[bool]=mapped_column(Boolean,default=False);music_usage_confirmed: Mapped[bool]=mapped_column(Boolean,default=False);status: Mapped[str]=mapped_column(String(32),default="queued");progress: Mapped[int]=mapped_column(Integer,default=0);attempts: Mapped[int]=mapped_column(Integer,default=0);safe_error: Mapped[str|None]=mapped_column(Text,nullable=True);tiktok_publish_id: Mapped[str|None]=mapped_column(String(128),nullable=True);tiktok_video_id: Mapped[str|None]=mapped_column(String(128),nullable=True);tiktok_share_url: Mapped[str|None]=mapped_column(Text,nullable=True);schedule_id: Mapped[str|None]=mapped_column(String(36),nullable=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
class PublishProject(Base):
    __tablename__="publish_projects"
    id: Mapped[str]=mapped_column(String(36),primary_key=True);workspace_id: Mapped[str]=mapped_column(String(36),index=True);status: Mapped[str]=mapped_column(String(16),default="pending");source_media_path: Mapped[str]=mapped_column(Text);title: Mapped[str|None]=mapped_column(String(255),nullable=True);description: Mapped[str|None]=mapped_column(Text,nullable=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc));updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc))

class PublishProjectItem(Base):
    __tablename__="publish_project_items";__table_args__=(UniqueConstraint("publish_project_id","platform","platform_upload_id",name="uq_publish_project_platform_upload"),)
    id: Mapped[str]=mapped_column(String(36),primary_key=True);publish_project_id: Mapped[str]=mapped_column(String(36),ForeignKey("publish_projects.id"),index=True);platform: Mapped[str]=mapped_column(String(16));platform_upload_id: Mapped[str]=mapped_column(String(36));created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))

class MediaAsset(Base):
    __tablename__ = "media_assets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    media_type: Mapped[str] = mapped_column(String(16))
    source_path: Mapped[str] = mapped_column(Text)
    canonical_path: Mapped[str] = mapped_column(Text, index=True)
    filename: Mapped[str] = mapped_column(String(255))
    extension: Mapped[str] = mapped_column(String(32))
    mime_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(128), index=True)
    hash_algorithm: Mapped[str] = mapped_column(String(32), default="sha256")
    status: Mapped[str] = mapped_column(String(16), default="active")
    duration_seconds: Mapped[float | None] = mapped_column(nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True); height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    frame_rate: Mapped[float | None] = mapped_column(nullable=True)
    video_codec: Mapped[str | None] = mapped_column(String(64), nullable=True); audio_codec: Mapped[str | None] = mapped_column(String(64), nullable=True)
    audio_sample_rate: Mapped[int | None] = mapped_column(Integer, nullable=True); audio_channels: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bit_rate: Mapped[int | None] = mapped_column(Integer, nullable=True); format_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True); description: Mapped[str | None] = mapped_column(Text, nullable=True); notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda:datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda:datetime.now(timezone.utc), onupdate=lambda:datetime.now(timezone.utc))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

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


class EditingProjectRecord(Base):
    """Explicit local editing project header; rational values never use floats."""
    __tablename__ = "editing_projects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    frame_rate_numerator: Mapped[int] = mapped_column(Integer)
    frame_rate_denominator: Mapped[int] = mapped_column(Integer)
    duration_numerator: Mapped[int] = mapped_column(Integer, default=0)
    duration_denominator: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class EditingTrackRecord(Base):
    __tablename__ = "editing_tracks"
    __table_args__ = (UniqueConstraint("project_id", "position", name="uq_editing_track_position"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("editing_projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255)); track_type: Mapped[str] = mapped_column(String(16)); position: Mapped[int] = mapped_column(Integer)


class EditingClipRecord(Base):
    __tablename__ = "editing_clips"
    __table_args__ = (UniqueConstraint("track_id", "position", name="uq_editing_clip_position"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    track_id: Mapped[str] = mapped_column(String(36), ForeignKey("editing_tracks.id", ondelete="CASCADE"), index=True)
    media_asset_id: Mapped[str] = mapped_column(String(36), ForeignKey("media_assets.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    timeline_start_numerator: Mapped[int] = mapped_column(Integer); timeline_start_denominator: Mapped[int] = mapped_column(Integer)
    source_in_numerator: Mapped[int] = mapped_column(Integer); source_in_denominator: Mapped[int] = mapped_column(Integer)
    source_out_numerator: Mapped[int] = mapped_column(Integer); source_out_denominator: Mapped[int] = mapped_column(Integer)
    muted: Mapped[bool] = mapped_column(Boolean, default=False); gain_millibels: Mapped[int] = mapped_column(Integer, default=0)
    fade_in_start_numerator: Mapped[int | None] = mapped_column(Integer, nullable=True); fade_in_start_denominator: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fade_in_duration_numerator: Mapped[int | None] = mapped_column(Integer, nullable=True); fade_in_duration_denominator: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fade_out_start_numerator: Mapped[int | None] = mapped_column(Integer, nullable=True); fade_out_start_denominator: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fade_out_duration_numerator: Mapped[int | None] = mapped_column(Integer, nullable=True); fade_out_duration_denominator: Mapped[int | None] = mapped_column(Integer, nullable=True)
    normalize: Mapped[bool] = mapped_column(Boolean, default=False); duck_against: Mapped[str | None] = mapped_column(String(36), nullable=True)


class EditingSubtitleCueRecord(Base):
    __tablename__ = "editing_subtitle_cues"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    track_id: Mapped[str] = mapped_column(String(36), ForeignKey("editing_tracks.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer); text: Mapped[str] = mapped_column(Text)
    start_numerator: Mapped[int] = mapped_column(Integer); start_denominator: Mapped[int] = mapped_column(Integer)
    end_numerator: Mapped[int] = mapped_column(Integer); end_denominator: Mapped[int] = mapped_column(Integer)
