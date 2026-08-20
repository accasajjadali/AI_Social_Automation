from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from app.database.models import Base
from app.database.migrations import apply_migrations


def create_session_factory(database_url: str):
    engine = create_engine(database_url, future=True)
    return sessionmaker(bind=engine, expire_on_commit=False)


def create_database(database_url: str) -> None:
    engine = create_engine(database_url, future=True)
    Base.metadata.create_all(engine)
    apply_migrations(engine)
    additions = {
        "content_assets": {"workspace_id": "VARCHAR(36)", "project_id": "VARCHAR(36)"},
        "audit_events": {"user_id": "VARCHAR(36)", "workspace_id": "VARCHAR(36)", "project_id": "VARCHAR(36)"},
        "social_accounts": {"display_name": "VARCHAR(128)", "account_identifier": "VARCHAR(255)", "username": "VARCHAR(128)", "status": "VARCHAR(16)", "notes": "TEXT", "last_connected_at": "DATETIME", "last_validation_at": "DATETIME", "channel_id": "VARCHAR(128)", "channel_title": "VARCHAR(255)", "channel_handle": "VARCHAR(255)", "channel_thumbnail_url": "TEXT"},
        "youtube_uploads": {"schedule_id": "VARCHAR(36)", "thumbnail_status": "VARCHAR(32) DEFAULT 'not_requested'", "thumbnail_warning": "TEXT", "playlist_ids_json": "TEXT DEFAULT '[]'", "playlist_results_json": "TEXT DEFAULT '{}'"},
        "schedules": {"youtube_upload_id": "VARCHAR(36)"},
        "schedule_runs": {"youtube_upload_id": "VARCHAR(36)"},
        "publishing_queue_entries": {"external_publication_id": "VARCHAR(128)"},
        "tiktok_uploads": {
            "user_confirmed": "BOOLEAN DEFAULT 0",
            "music_usage_confirmed": "BOOLEAN DEFAULT 0",
        },
        "youtube_pilot_evidence": {"approved_media_path": "TEXT", "one_file_only": "BOOLEAN DEFAULT 1", "private_only": "BOOLEAN DEFAULT 1", "scheduling_allowed": "BOOLEAN DEFAULT 0", "batch_allowed": "BOOLEAN DEFAULT 0", "retry_after_ambiguous_allowed": "BOOLEAN DEFAULT 0", "pilot_transport_configured": "BOOLEAN DEFAULT 0", "pilot_execution_state": "VARCHAR(32) DEFAULT 'not_started'", "pilot_attempt_id": "VARCHAR(64)", "pilot_video_id": "VARCHAR(128)", "pilot_completed_at": "DATETIME"},
    }
    with engine.begin() as connection:
        inspector = inspect(connection)
        for table, columns in additions.items():
            if not inspector.has_table(table):
                continue
            existing = {item["name"] for item in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
        if inspector.has_table("social_accounts"):
            columns = {item["name"] for item in inspect(connection).get_columns("social_accounts")}
            if {"account_name", "display_name"}.issubset(columns):
                connection.execute(text("UPDATE social_accounts SET display_name = account_name WHERE (display_name IS NULL OR trim(display_name) = '') AND account_name IS NOT NULL"))
                connection.execute(text("UPDATE social_accounts SET account_name = display_name WHERE (account_name IS NULL OR trim(account_name) = '') AND display_name IS NOT NULL"))
            if {"connection_status", "status"}.issubset(columns):
                # Legacy values pending/expired/error map deterministically to configured/invalid/invalid.
                connection.execute(text("UPDATE social_accounts SET status = CASE connection_status WHEN 'pending' THEN 'configured' WHEN 'expired' THEN 'invalid' WHEN 'error' THEN 'invalid' ELSE connection_status END WHERE status IS NULL OR trim(status) = ''"))
                connection.execute(text("UPDATE social_accounts SET connection_status = status WHERE connection_status IS NULL OR trim(connection_status) = ''"))
    engine.dispose()
