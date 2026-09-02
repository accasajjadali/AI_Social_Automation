"""Workspace-bound application service for explicit Accounts & Folder Mappings."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.application.folder_routing import FolderAccountMapping, FolderRoutingError, SourceFolder
from app.domain.publishing import PublishingPlatform


class FolderMappingsService:
    def __init__(self, repository, accounts, profiles, workspace_id: str, scanner=None):
        if not isinstance(workspace_id, str) or not workspace_id.strip():
            raise ValueError("workspace_id is required")
        self.repository, self.accounts, self.profiles, self.workspace_id, self.scanner = repository, accounts, profiles, workspace_id, scanner

    def folders(self): return self.repository.list_folders(self.workspace_id)
    def mappings(self, include_retired=False): return self.repository.list_mappings(self.workspace_id, include_retired=include_retired)
    def accounts_for_mapping(self): return tuple(self.accounts.list(self.workspace_id))
    def profiles_for_mapping(self): return tuple(self.profiles.list())

    def create_folder(self, path: str, label: str | None = None):
        value = str(Path(path).resolve(strict=False)) if isinstance(path, str) and path.strip() else ""
        if not value:
            raise FolderRoutingError("A source folder is required.")
        return self.repository.create_folder(SourceFolder(str(uuid4()), self.workspace_id, value, label or Path(value).name or value))

    def create_mapping(self, *, folder_id: str, account_id: str, channel_profile_id: str | None = None, configuration=None, enabled=True):
        account = self.accounts.get(self.workspace_id, account_id)
        if account is None:
            raise FolderRoutingError("Select a connected destination account.")
        values = dict(configuration or {})
        tracking = dict(values.get("source_tracking", {}))
        tracking.setdefault("mode", "new_only")
        tracking.setdefault("activated_at", datetime.now(timezone.utc).isoformat())
        values["source_tracking"] = tracking
        restored = self.repository.restore_mapping(
            self.workspace_id, folder_id, account.id,
            channel_profile_id=channel_profile_id,
            configuration=values,
            enabled=enabled,
        )
        if restored is not None:
            return restored
        return self.repository.create_mapping(FolderAccountMapping(
            str(uuid4()), self.workspace_id, folder_id, account.id, PublishingPlatform.parse(account.platform),
            account.account_identifier, channel_profile_id, values, enabled,
        ))

    def pause(self, mapping_id: str): return self.repository.set_mapping_enabled(self.workspace_id, mapping_id, False)
    def enable(self, mapping_id: str): return self.repository.set_mapping_enabled(self.workspace_id, mapping_id, True)
    def retire(self, mapping_id: str): return self.repository.retire_mapping(self.workspace_id, mapping_id)
    def scan(self, mapping_id: str):
        if self.scanner is None: raise FolderRoutingError("Folder scanning is unavailable.")
        return self.scanner.scan_mapping(self.workspace_id, mapping_id)
