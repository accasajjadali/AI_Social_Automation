"""Forward-only additive migration ledger for local schema checkpoints."""
from __future__ import annotations
from sqlalchemy import text
CURRENT_SCHEMA_VERSION=1
class MigrationError(ValueError): pass
def apply_migrations(engine):
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE IF NOT EXISTS application_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"))
        version=connection.execute(text("SELECT COALESCE(MAX(version),0) FROM application_migrations")).scalar_one()
        if version>CURRENT_SCHEMA_VERSION: raise MigrationError("Database schema is newer than this application.")
        for item in range(version+1,CURRENT_SCHEMA_VERSION+1): connection.execute(text("INSERT INTO application_migrations(version,applied_at) VALUES (:version,CURRENT_TIMESTAMP)"),{"version":item})
        return CURRENT_SCHEMA_VERSION
