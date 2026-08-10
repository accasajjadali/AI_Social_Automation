"""Deterministic non-secret S7.7 diagnostics, logging, migration, backup tests."""
from datetime import UTC, datetime
import json, logging, sqlite3
import pytest

from app.database.migrations import CURRENT_SCHEMA_VERSION, MigrationError, apply_migrations
from app.database.session import create_database, create_session_factory
from app.security.redaction import redact
from app.storage.backup import BackupError, LocalBackupService
from app.storage.diagnostics import DiagnosticsService
from app.storage.local_logging import configure_local_logging

NOW=lambda:datetime(2026,1,1,tzinfo=UTC)

def database(tmp_path):
    tmp_path.mkdir(parents=True,exist_ok=True); path=tmp_path/"active.sqlite3"; create_database(f"sqlite:///{path}"); return path

def test_redaction_diagnostics_are_deterministic_bounded_and_secret_free(tmp_path):
    path=database(tmp_path); sessions=create_session_factory(f"sqlite:///{path}")
    report=DiagnosticsService(sessions=sessions,workspace_id="workspace",now=NOW,adapter_states=("youtube unavailable",)).collect()
    data=json.loads(report.to_json())
    assert list(data)==sorted(data) and data["generated_at"].endswith("+00:00")
    assert "private-value" not in report.to_json().casefold() and "authorization" not in report.to_json().casefold()
    assert "[redacted]" in redact("Authorization: Bearer abc.def")

def test_rotating_logger_redacts_and_reuses_handler(tmp_path):
    logger=configure_local_logging(tmp_path,name="test-log",max_bytes=64,backups=1); logger.info("access_token=private-value")
    again=configure_local_logging(tmp_path,name="test-log",max_bytes=64,backups=1)
    for handler in logger.handlers: handler.flush()
    assert again is logger and len(logger.handlers)==1
    assert "private-value" not in (tmp_path/"test-log.log").read_text(encoding="utf-8")

def test_backup_excludes_secrets_restores_only_after_manifest_and_integrity_validation(tmp_path):
    active=database(tmp_path/"active"); settings=tmp_path/"active"/"settings.json"; settings.write_text('{"safe":true}',encoding="utf-8"); destination=tmp_path/"backups"; destination.mkdir()
    service=LocalBackupService(database_path=active,settings_path=settings,now=NOW); backup=service.create(destination)
    manifest=json.loads((backup/"manifest.json").read_text()); assert manifest["secrets_included"] is False and manifest["artifacts"]==["database.sqlite3","settings.json"]
    original=active.read_bytes()
    with pytest.raises(BackupError,match="confirmation"): service.restore(backup)
    (backup/"manifest.json").write_text('{"unsafe":true}',encoding="utf-8")
    with pytest.raises(BackupError): service.restore(backup,confirmed=True)
    assert active.read_bytes()==original

def test_restore_replaces_only_verified_staged_database_and_settings(tmp_path):
    active=database(tmp_path/"active"); settings=tmp_path/"active"/"settings.json"; settings.write_text('{"version":1}',encoding="utf-8"); destination=tmp_path/"backups"; destination.mkdir(); service=LocalBackupService(database_path=active,settings_path=settings,now=NOW); backup=service.create(destination)
    connection=sqlite3.connect(active); connection.execute("CREATE TABLE changed (id integer)"); connection.commit(); connection.close(); settings.write_text('{"version":2}',encoding="utf-8")
    service.restore(backup,confirmed=True)
    connection=sqlite3.connect(active); assert connection.execute("SELECT name FROM sqlite_master WHERE name='changed'").fetchone() is None; connection.close()
    assert settings.read_text(encoding="utf-8")=='{"version":1}'

def test_backup_rejects_unsafe_destination_and_removes_partial_artifacts(tmp_path):
    active=database(tmp_path); service=LocalBackupService(database_path=active,now=NOW)
    with pytest.raises(BackupError): service.create(tmp_path)
    with pytest.raises(BackupError): service.create(tmp_path/"missing")
    assert not list(tmp_path.glob(".*.partial"))

def test_migrations_are_idempotent_and_reject_future_schema(tmp_path):
    path=database(tmp_path); from sqlalchemy import create_engine,text
    engine=create_engine(f"sqlite:///{path}"); assert apply_migrations(engine)==CURRENT_SCHEMA_VERSION and apply_migrations(engine)==CURRENT_SCHEMA_VERSION
    with engine.begin() as connection: connection.execute(text("INSERT INTO application_migrations(version,applied_at) VALUES (:version,'now')"), {"version": CURRENT_SCHEMA_VERSION + 1})
    with pytest.raises(MigrationError,match="newer"): apply_migrations(engine)
