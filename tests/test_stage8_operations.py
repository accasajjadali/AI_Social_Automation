import json
from datetime import UTC, datetime
from pathlib import Path

from app.application.operations import OperationsController
from app.database.session import create_database
from app.storage.backup import LocalBackupService
from app.storage.diagnostics import DiagnosticsReport


class Diagnostics:
    def __init__(self, data): self.data = data
    def collect(self): return DiagnosticsReport("2026-01-02T03:04:05+00:00", self.data)


def controller(tmp_path):
    active = tmp_path / "active"; active.mkdir()
    database = active / "active.sqlite3"; create_database(f"sqlite:///{database}")
    destination = tmp_path / "backups"; destination.mkdir()
    diagnostics = Diagnostics({"adapters": ("youtube unavailable",), "queue": {"queued": 2}, "schedules": {"pending": 1}, "secret_store": "unavailable", "workspace": "configured", "audit_failures": ("queue_failed",)})
    return OperationsController(diagnostics=diagnostics, backup=LocalBackupService(database_path=database, now=lambda: datetime(2026, 1, 2, tzinfo=UTC)), workspace_id="workspace"), destination, database


def test_operations_status_is_deterministic_secret_free_and_remote_disabled(tmp_path):
    operations, _, _ = controller(tmp_path)
    state = operations.refresh()

    assert tuple(label for label, _, _ in state.entries) == tuple(sorted(label for label, _, _ in state.entries))
    assert ("Publishing activation", "disabled", "blocked") in state.entries
    assert ("Credential store", "unavailable", "unavailable") in state.entries
    assert state.recent_failures == ("queue_failed",)


def test_diagnostics_export_is_bounded_predictable_and_sanitizes_write_failure(tmp_path):
    operations, destination, _ = controller(tmp_path)
    result = operations.export_diagnostics(destination)
    assert result.severity == "success" and result.artifact.name == "diagnostics-20260102T030405Z.json"
    assert json.loads(result.artifact.read_text()) ["workspace"] == "configured"
    failed = operations.export_diagnostics(tmp_path / "missing")
    assert failed.reference_code == "diagnostics_failed" and "missing" not in failed.message


def test_backup_validate_restore_requires_confirmation_and_preserves_current_data_on_failure(tmp_path):
    operations, destination, database = controller(tmp_path)
    created = operations.create_backup(destination)
    assert created.severity == "success" and created.artifact.is_dir()
    assert operations.validate_restore(created.artifact).reference_code == "restore_confirmation_required"
    assert operations.restore(created.artifact).reference_code == "restore_confirmation_required"
    original = database.read_bytes()
    invalid = operations.restore(destination / "missing", confirmed=True)
    assert invalid.reference_code == "restore_failed" and database.read_bytes() == original


def test_restore_success_requires_restart_and_never_claims_credentials_restored(tmp_path):
    operations, destination, _ = controller(tmp_path)
    backup = operations.create_backup(destination).artifact
    result = operations.restore(backup, confirmed=True)
    assert result.reference_code == "restart_required"
    assert "reconnect credentials" in result.message.casefold()


def test_operations_controller_returns_safe_messages_for_unexpected_failures(tmp_path):
    class BrokenBackup:
        def create(self, _): raise RuntimeError("access_token=private-value")
        def validate(self, _): raise RuntimeError("Authorization: Bearer private-value")
        def restore(self, _, **__): raise RuntimeError("refresh_token=private-value")
    operations = OperationsController(diagnostics=Diagnostics({"workspace": "configured"}), backup=BrokenBackup(), workspace_id="workspace")
    for result in (operations.create_backup(tmp_path), operations.validate_restore(tmp_path), operations.restore(tmp_path, confirmed=True)):
        assert "private-value" not in result.message and "token" not in result.message.casefold()


def test_operations_stop_cleanly_on_shutdown_and_never_start_new_work(tmp_path):
    operations, destination, _ = controller(tmp_path)
    operations.dispose()
    assert operations.create_backup(destination).reference_code == "operations_stopped"
    assert operations.export_diagnostics(destination).reference_code == "operations_stopped"
    assert operations.refresh().entries == (("Operations", "stopped", "blocked"),)
