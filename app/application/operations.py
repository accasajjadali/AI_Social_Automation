"""Qt-free local operations, recovery, and support presentation boundary."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timezone
from pathlib import Path
import json

from app.database.migrations import CURRENT_SCHEMA_VERSION, MigrationError
from app.version import APPLICATION_VERSION


@dataclass(frozen=True)
class OperationResult:
    severity: str
    message: str
    reference_code: str = ""
    artifact: Path | None = None


@dataclass(frozen=True)
class OperationsStatus:
    entries: tuple[tuple[str, str, str], ...]
    recent_failures: tuple[str, ...] = ()


class OperationsController:
    """One secret-free controller over the Stage 7 local operation services."""

    def __init__(self, *, diagnostics, backup, workspace_id: str, release_channel="internal", schema_version=CURRENT_SCHEMA_VERSION):
        self.diagnostics, self.backup = diagnostics, backup
        self.workspace_id, self.release_channel, self.schema_version = workspace_id, release_channel, schema_version
        self.last_backup: Path | None = None
        self.last_result = OperationResult("info", "Operations are ready.")
        self.disposed = False

    @staticmethod
    def _failure(code: str, message: str) -> OperationResult:
        return OperationResult("warning", message, code)

    def refresh(self) -> OperationsStatus:
        if self.disposed:
            return OperationsStatus((("Operations", "stopped", "blocked"),))
        try:
            report = self.diagnostics.collect().data
            queue = sum(report.get("queue", {}).values())
            schedules = sum(report.get("schedules", {}).values())
            entries = (
                ("Adapter readiness", ", ".join(report.get("adapters", ())) or "unavailable", "blocked"),
                ("Application version", APPLICATION_VERSION, "healthy"),
                ("Credential store", report.get("secret_store", "unavailable"), "unavailable" if report.get("secret_store") == "unavailable" else "healthy"),
                ("Publishing activation", "disabled", "blocked"),
                ("Queue health", f"{queue} local item(s)", "healthy"),
                ("Release channel", self.release_channel, "healthy"),
                ("Schedule health", f"{schedules} local item(s)", "healthy"),
                ("Schema version", str(self.schema_version), "healthy"),
                ("Workspace", "configured" if report.get("workspace") == "configured" else "unavailable", "healthy" if report.get("workspace") == "configured" else "unavailable"),
                ("Last backup", "not created" if self.last_backup is None else self.last_backup.name, "warning" if self.last_backup is None else "healthy"),
            )
            return OperationsStatus(tuple(sorted(entries)), tuple(report.get("audit_failures", ())))
        except MigrationError:
            self.last_result = self._failure("schema_future", "This workspace was created by a newer application. Use a compatible version.")
        except Exception:
            self.last_result = self._failure("operations_unavailable", "Local operations are unavailable. Review diagnostics and recovery guidance.")
        return OperationsStatus((("Workspace", "unavailable", "unavailable"),))

    def export_diagnostics(self, destination: Path) -> OperationResult:
        if self.disposed: return self._failure("operations_stopped", "Operations are stopped during shutdown.")
        try:
            destination = Path(destination)
            if not destination.is_dir(): raise ValueError
            report = self.diagnostics.collect()
            stamp = report.generated_at.replace("+00:00", "Z").replace(":", "").replace("-", "")
            output = destination / f"diagnostics-{stamp}.json"
            output.write_text(report.to_json(), encoding="utf-8")
            self.last_result = OperationResult("success", "Diagnostics were exported locally.", "diagnostics_exported", output)
        except Exception:
            self.last_result = self._failure("diagnostics_failed", "Diagnostics could not be exported. Check the selected folder and try again.")
        return self.last_result

    def create_backup(self, destination: Path) -> OperationResult:
        if self.disposed: return self._failure("operations_stopped", "Operations are stopped during shutdown.")
        try:
            self.last_backup = self.backup.create(destination)
            self.last_result = OperationResult("success", "A secret-free local backup was created.", "backup_created", self.last_backup)
        except Exception:
            self.last_result = self._failure("backup_failed", "Backup could not be created. Check the selected folder and try again.")
        return self.last_result

    def validate_restore(self, source: Path) -> OperationResult:
        if self.disposed: return self._failure("operations_stopped", "Operations are stopped during shutdown.")
        try:
            self.backup.validate(source)
            self.last_result = OperationResult("warning", "Backup is valid. Restoring replaces local database settings and requires restart; credentials must reconnect.", "restore_confirmation_required")
        except Exception:
            self.last_result = self._failure("restore_invalid", "The selected backup is unavailable or unsafe. The current workspace was not changed.")
        return self.last_result

    def restore(self, source: Path, *, confirmed: bool = False) -> OperationResult:
        if self.disposed: return self._failure("operations_stopped", "Operations are stopped during shutdown.")
        if not confirmed:
            self.last_result = self._failure("restore_confirmation_required", "Restore requires explicit confirmation. The current workspace was not changed.")
            return self.last_result
        try:
            self.backup.restore(source, confirmed=True)
            self.last_result = OperationResult("success", "Backup was restored locally. Restart the application and reconnect credentials.", "restart_required")
        except Exception:
            self.last_result = self._failure("restore_failed", "Backup could not be restored safely. The current workspace was not changed.")
        return self.last_result

    def support_summary(self) -> str:
        return "Local support: collect diagnostics, keep a verified backup, and review release-governance.md. Remote publishing is disabled."

    def dispose(self) -> None:
        """Prevent new local operations once application shutdown begins."""
        self.disposed = True
