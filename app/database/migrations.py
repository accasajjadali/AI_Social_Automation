"""Forward-only additive migration ledger for local schema checkpoints."""
from __future__ import annotations
from sqlalchemy import inspect, text
CURRENT_SCHEMA_VERSION=11
class MigrationError(ValueError): pass
def apply_migrations(engine):
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE IF NOT EXISTS application_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"))
        version=connection.execute(text("SELECT COALESCE(MAX(version),0) FROM application_migrations")).scalar_one()
        if version>CURRENT_SCHEMA_VERSION: raise MigrationError("Database schema is newer than this application.")
        for item in range(version+1,CURRENT_SCHEMA_VERSION+1):
            if item == 2:
                connection.execute(text("""CREATE TABLE IF NOT EXISTS channel_profiles (
                    id VARCHAR(128) PRIMARY KEY NOT NULL,
                    workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
                    name VARCHAR(120) NOT NULL,
                    platform VARCHAR(32) NOT NULL,
                    profile_json TEXT NOT NULL,
                    is_default BOOLEAN NOT NULL DEFAULT 0,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    CONSTRAINT uq_channel_profile_workspace_name UNIQUE (workspace_id, name)
                )"""))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_channel_profiles_workspace_id ON channel_profiles (workspace_id)"))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_channel_profiles_platform ON channel_profiles (platform)"))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_channel_profiles_is_default ON channel_profiles (is_default)"))
            if item == 3:
                connection.execute(text("""CREATE TABLE IF NOT EXISTS folder_sources (
                    id VARCHAR(36) PRIMARY KEY NOT NULL,
                    workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
                    canonical_path TEXT NOT NULL,
                    label VARCHAR(255) NOT NULL,
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    CONSTRAINT uq_folder_source_workspace_path UNIQUE (workspace_id, canonical_path)
                )"""))
                connection.execute(text("""CREATE TABLE IF NOT EXISTS folder_account_mappings (
                    id VARCHAR(36) PRIMARY KEY NOT NULL,
                    workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
                    source_folder_id VARCHAR(36) NOT NULL REFERENCES folder_sources(id),
                    account_id VARCHAR(36) NOT NULL REFERENCES social_accounts(id),
                    platform VARCHAR(32) NOT NULL,
                    destination_identity VARCHAR(255) NOT NULL,
                    channel_profile_id VARCHAR(128) REFERENCES channel_profiles(id),
                    configuration_json TEXT NOT NULL DEFAULT '{}',
                    enabled BOOLEAN NOT NULL DEFAULT 1,
                    retired_at DATETIME,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    CONSTRAINT uq_folder_account_mapping UNIQUE (workspace_id, source_folder_id, account_id)
                )"""))
                connection.execute(text("""CREATE TABLE IF NOT EXISTS folder_source_files (
                    id VARCHAR(36) PRIMARY KEY NOT NULL,
                    workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
                    mapping_id VARCHAR(36) NOT NULL REFERENCES folder_account_mappings(id),
                    source_fingerprint VARCHAR(128) NOT NULL,
                    source_path TEXT NOT NULL,
                    state VARCHAR(16) NOT NULL DEFAULT 'discovered',
                    remote_post_id VARCHAR(128),
                    safe_error_code VARCHAR(64),
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    CONSTRAINT uq_folder_mapping_fingerprint UNIQUE (mapping_id, source_fingerprint)
                )"""))
                connection.execute(text("""CREATE TABLE IF NOT EXISTS folder_automation_runs (
                    id VARCHAR(36) PRIMARY KEY NOT NULL,
                    workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
                    mapping_id VARCHAR(36) NOT NULL REFERENCES folder_account_mappings(id),
                    state VARCHAR(16) NOT NULL DEFAULT 'created',
                    safe_error_code VARCHAR(64),
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )"""))
                connection.execute(text("""CREATE TABLE IF NOT EXISTS folder_derived_outputs (
                    id VARCHAR(36) PRIMARY KEY NOT NULL,
                    workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
                    mapping_id VARCHAR(36) NOT NULL REFERENCES folder_account_mappings(id),
                    source_file_id VARCHAR(36) NOT NULL REFERENCES folder_source_files(id),
                    output_path TEXT NOT NULL,
                    output_hash VARCHAR(128) NOT NULL,
                    state VARCHAR(16) NOT NULL DEFAULT 'planned',
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    CONSTRAINT uq_folder_output_identity UNIQUE (mapping_id, source_file_id, output_hash)
                )"""))
                for index, table, column in (
                    ("ix_folder_sources_workspace_id", "folder_sources", "workspace_id"),
                    ("ix_folder_account_mappings_workspace_id", "folder_account_mappings", "workspace_id"),
                    ("ix_folder_account_mappings_source_folder_id", "folder_account_mappings", "source_folder_id"),
                    ("ix_folder_account_mappings_account_id", "folder_account_mappings", "account_id"),
                    ("ix_folder_source_files_mapping_id", "folder_source_files", "mapping_id"),
                    ("ix_folder_automation_runs_mapping_id", "folder_automation_runs", "mapping_id"),
                    ("ix_folder_derived_outputs_mapping_id", "folder_derived_outputs", "mapping_id"),
                ):
                    connection.execute(text(f"CREATE INDEX IF NOT EXISTS {index} ON {table} ({column})"))
            if item == 4:
                columns = {item["name"] for item in inspect(connection).get_columns("folder_source_files")}
                if "probe_json" not in columns: connection.execute(text("ALTER TABLE folder_source_files ADD COLUMN probe_json TEXT"))
                if "eligibility" not in columns: connection.execute(text("ALTER TABLE folder_source_files ADD COLUMN eligibility VARCHAR(24) NOT NULL DEFAULT 'pending'"))
            if item == 5:
                connection.execute(text("""CREATE TABLE IF NOT EXISTS transcripts (
                    id VARCHAR(36) PRIMARY KEY NOT NULL, workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
                    mapping_id VARCHAR(36) NOT NULL REFERENCES folder_account_mappings(id), source_file_id VARCHAR(36) NOT NULL REFERENCES folder_source_files(id),
                    run_id VARCHAR(36) REFERENCES folder_automation_runs(id), source_fingerprint VARCHAR(128) NOT NULL,
                    state VARCHAR(16) NOT NULL, provider_id VARCHAR(80) NOT NULL, language VARCHAR(32) NOT NULL,
                    text TEXT NOT NULL DEFAULT '', segments_json TEXT NOT NULL DEFAULT '[]', safe_error_code VARCHAR(64),
                    created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL
                )"""))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_transcripts_identity ON transcripts (workspace_id,mapping_id,source_file_id,source_fingerprint)"))
            if item == 6:
                connection.execute(text("""CREATE TABLE IF NOT EXISTS clip_proposals (
                    id VARCHAR(36) PRIMARY KEY NOT NULL, workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
                    mapping_id VARCHAR(36) NOT NULL REFERENCES folder_account_mappings(id), source_file_id VARCHAR(36) NOT NULL REFERENCES folder_source_files(id),
                    run_id VARCHAR(36) REFERENCES folder_automation_runs(id), transcript_id VARCHAR(36) NOT NULL REFERENCES transcripts(id),
                    source_fingerprint VARCHAR(128) NOT NULL, policy_version VARCHAR(64) NOT NULL, state VARCHAR(16) NOT NULL DEFAULT 'active',
                    start_seconds FLOAT NOT NULL, end_seconds FLOAT NOT NULL, score FLOAT NOT NULL,
                    score_components_json TEXT NOT NULL, reasons_json TEXT NOT NULL, transcript_excerpt TEXT NOT NULL,
                    hook_candidate TEXT NOT NULL, warnings_json TEXT NOT NULL DEFAULT '[]', rank INTEGER NOT NULL,
                    created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL
                )"""))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_clip_proposals_identity ON clip_proposals (workspace_id,mapping_id,source_file_id,transcript_id,source_fingerprint,policy_version)"))
            if item == 7:
                connection.execute(text("""CREATE TABLE IF NOT EXISTS render_attempts (id VARCHAR(36) PRIMARY KEY NOT NULL, workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id), mapping_id VARCHAR(36) NOT NULL REFERENCES folder_account_mappings(id), source_file_id VARCHAR(36) NOT NULL REFERENCES folder_source_files(id), run_id VARCHAR(36) REFERENCES folder_automation_runs(id), proposal_id VARCHAR(36) REFERENCES clip_proposals(id), edit_plan_id VARCHAR(64) NOT NULL, source_fingerprint VARCHAR(128) NOT NULL, attempt_number INTEGER NOT NULL, state VARCHAR(16) NOT NULL, progress INTEGER NOT NULL DEFAULT 0, tool_version VARCHAR(160), partial_identity VARCHAR(128), final_path TEXT, output_hash VARCHAR(128), probe_json TEXT, warnings_json TEXT NOT NULL DEFAULT '[]', safe_error_code VARCHAR(64), created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)"""))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_render_attempts_identity ON render_attempts (workspace_id,mapping_id,source_file_id,edit_plan_id,state)"))
            if item == 8:
                connection.execute(text("""CREATE TABLE IF NOT EXISTS subtitle_artifacts (id VARCHAR(36) PRIMARY KEY NOT NULL, workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id), mapping_id VARCHAR(36) NOT NULL REFERENCES folder_account_mappings(id), source_file_id VARCHAR(36) NOT NULL REFERENCES folder_source_files(id), render_attempt_id VARCHAR(36) REFERENCES render_attempts(id), transcript_id VARCHAR(36) REFERENCES transcripts(id), proposal_id VARCHAR(36) REFERENCES clip_proposals(id), edit_plan_id VARCHAR(64), source_fingerprint VARCHAR(128) NOT NULL, mode VARCHAR(16) NOT NULL, format VARCHAR(16) NOT NULL, policy_version VARCHAR(64) NOT NULL, state VARCHAR(16) NOT NULL, artifact_path TEXT, content_hash VARCHAR(128), warnings_json TEXT NOT NULL DEFAULT '[]', safe_error_code VARCHAR(64), created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)"""))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_subtitle_artifacts_identity ON subtitle_artifacts (workspace_id,mapping_id,source_file_id,source_fingerprint,policy_version,state)"))
            if item == 9:
                connection.execute(text("""CREATE TABLE IF NOT EXISTS folder_video_reviews (
                    id VARCHAR(36) PRIMARY KEY NOT NULL,
                    workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
                    mapping_id VARCHAR(36) NOT NULL REFERENCES folder_account_mappings(id),
                    source_file_id VARCHAR(36) NOT NULL REFERENCES folder_source_files(id),
                    source_fingerprint VARCHAR(128) NOT NULL,
                    summary TEXT NOT NULL, hook TEXT NOT NULL, title TEXT NOT NULL,
                    description TEXT NOT NULL, tags_json TEXT NOT NULL,
                    hashtags_json TEXT NOT NULL, editing_guidance TEXT NOT NULL,
                    approved BOOLEAN NOT NULL DEFAULT 0,
                    approved_at DATETIME, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
                    CONSTRAINT uq_folder_video_review_identity UNIQUE (workspace_id, mapping_id, source_file_id)
                )"""))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_folder_video_reviews_identity ON folder_video_reviews (workspace_id,mapping_id,source_file_id,source_fingerprint)"))
            if item == 10:
                connection.execute(text("""CREATE TABLE IF NOT EXISTS approved_review_renders (
                    id VARCHAR(64) PRIMARY KEY NOT NULL,
                    workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
                    mapping_id VARCHAR(36) NOT NULL REFERENCES folder_account_mappings(id),
                    source_file_id VARCHAR(36) NOT NULL REFERENCES folder_source_files(id),
                    source_fingerprint VARCHAR(128) NOT NULL,
                    review_updated_at DATETIME NOT NULL, plan_json TEXT NOT NULL,
                    output_path TEXT NOT NULL, output_hash VARCHAR(128),
                    status VARCHAR(16) NOT NULL, progress INTEGER NOT NULL DEFAULT 0,
                    safe_error_code VARCHAR(64), created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
                    CONSTRAINT uq_approved_review_render_identity UNIQUE (workspace_id,mapping_id,source_file_id,id)
                )"""))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_approved_review_renders_scope ON approved_review_renders (workspace_id,mapping_id,source_file_id,source_fingerprint,status)"))
            if item == 11 and inspect(connection).has_table("youtube_uploads"):
                columns = {column["name"] for column in inspect(connection).get_columns("youtube_uploads")}
                if "made_for_kids" not in columns:
                    connection.execute(text("ALTER TABLE youtube_uploads ADD COLUMN made_for_kids BOOLEAN NOT NULL DEFAULT 0"))
            connection.execute(text("INSERT INTO application_migrations(version,applied_at) VALUES (:version,CURRENT_TIMESTAMP)"),{"version":item})
        return CURRENT_SCHEMA_VERSION
