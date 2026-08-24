from sqlalchemy import create_engine, inspect, text

from app.database.migrations import CURRENT_SCHEMA_VERSION, apply_migrations


def test_schema_version_11_adds_youtube_audience_column(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE application_migrations "
            "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
        ))
        connection.execute(text(
            "INSERT INTO application_migrations(version, applied_at) "
            "VALUES (10, CURRENT_TIMESTAMP)"
        ))
        connection.execute(text(
            "CREATE TABLE youtube_uploads "
            "(id VARCHAR(36) PRIMARY KEY NOT NULL)"
        ))

    assert "made_for_kids" not in {
        column["name"] for column in inspect(engine).get_columns("youtube_uploads")
    }

    assert apply_migrations(engine) == CURRENT_SCHEMA_VERSION == 11

    columns = {
        column["name"]: column
        for column in inspect(engine).get_columns("youtube_uploads")
    }
    assert "made_for_kids" in columns
    with engine.connect() as connection:
        version = connection.execute(text(
            "SELECT MAX(version) FROM application_migrations"
        )).scalar_one()
    assert version == 11
