"""Forward-only additive migration ledger for local schema checkpoints."""
from __future__ import annotations
from sqlalchemy import text
CURRENT_SCHEMA_VERSION=2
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
            connection.execute(text("INSERT INTO application_migrations(version,applied_at) VALUES (:version,CURRENT_TIMESTAMP)"),{"version":item})
        return CURRENT_SCHEMA_VERSION
