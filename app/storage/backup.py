"""Staged non-secret SQLite/settings backup and explicit restore boundary."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import json, os, shutil, sqlite3, uuid

BACKUP_FORMAT_VERSION=1
class BackupError(ValueError): pass

class LocalBackupService:
    def __init__(self, *, database_path, settings_path=None, now=lambda:datetime.now(timezone.utc)):
        self.database_path=Path(database_path); self.settings_path=None if settings_path is None else Path(settings_path); self.now=now
    def create(self, destination):
        destination=Path(destination)
        if not destination.exists() or not destination.is_dir(): raise BackupError("Backup destination must be an existing directory.")
        if self.database_path.resolve().parent in destination.resolve().parents or destination.resolve()==self.database_path.resolve().parent: raise BackupError("Backup destination must be outside active data.")
        identity=f"backup-{self.now().astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"; temporary=destination/f".{identity}.partial"; final=destination/identity
        try:
            temporary.mkdir(); target=temporary/"database.sqlite3"; source=sqlite3.connect(self.database_path); copied=sqlite3.connect(target)
            with copied: source.backup(copied)
            source.close(); copied.close(); artifacts=["database.sqlite3"]
            if self.settings_path is not None and self.settings_path.is_file(): shutil.copy2(self.settings_path,temporary/"settings.json"); artifacts.append("settings.json")
            manifest={"artifacts":artifacts,"created_at":self.now().astimezone(timezone.utc).isoformat(),"format_version":BACKUP_FORMAT_VERSION,"secrets_included":False}
            (temporary/"manifest.json").write_text(json.dumps(manifest,sort_keys=True),encoding="utf-8"); os.replace(temporary,final); return final
        except Exception as error:
            shutil.rmtree(temporary,ignore_errors=True); raise BackupError("Backup could not be created safely.") from error
    def restore(self, source, *, confirmed=False):
        if not confirmed: raise BackupError("Restore requires explicit confirmation.")
        source=Path(source); manifest=self._manifest(source); stage=self.database_path.with_suffix(self.database_path.suffix+".restore")
        try:
            shutil.copy2(source/"database.sqlite3",stage)
            connection=sqlite3.connect(stage); integrity=connection.execute("PRAGMA integrity_check").fetchone()[0]; connection.close()
            if integrity!="ok": raise BackupError("Backup database integrity check failed.")
            try:
                os.replace(stage,self.database_path)
            except PermissionError:
                # SQLite files can remain briefly held by a local pooled engine
                # on Windows. Both files were integrity-checked before this
                # controlled in-place SQLite backup replacement begins.
                source_connection=sqlite3.connect(stage); active_connection=sqlite3.connect(self.database_path)
                with active_connection: source_connection.backup(active_connection)
                source_connection.close(); active_connection.close()
            if "settings.json" in manifest["artifacts"] and self.settings_path is not None: shutil.copy2(source/"settings.json",self.settings_path)
        except BackupError: raise
        except Exception as error: raise BackupError("Backup could not be restored safely.") from error
        finally: stage.unlink(missing_ok=True)
    def validate(self, source):
        """Validate a backup without replacing current local data."""
        source=Path(source); self._manifest(source)
        try:
            connection=sqlite3.connect(source/"database.sqlite3")
            integrity=connection.execute("PRAGMA integrity_check").fetchone()[0]
            connection.close()
            if integrity!="ok": raise BackupError("Backup database integrity check failed.")
        except BackupError: raise
        except Exception as error: raise BackupError("Backup could not be validated safely.") from error
        return True
    def _manifest(self, source):
        try: data=json.loads((source/"manifest.json").read_text(encoding="utf-8"))
        except Exception as error: raise BackupError("Backup manifest is invalid.") from error
        if not isinstance(data,dict) or set(data)!={"artifacts","created_at","format_version","secrets_included"} or data["format_version"]!=BACKUP_FORMAT_VERSION or data["secrets_included"] is not False or not isinstance(data["artifacts"],list) or "database.sqlite3" not in data["artifacts"] or any("secret" in name.casefold() or Path(name).name!=name for name in data["artifacts"]): raise BackupError("Backup manifest is unsupported or unsafe.")
        if not (source/"database.sqlite3").is_file(): raise BackupError("Backup is incomplete.")
        return data
