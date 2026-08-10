"""Qt-free application services used by the Stage 5 desktop client."""
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from app.domain.editing.exports import ExportRequest, plan_export
from app.application.channel_profiles import ChannelProfile


class ChannelProfileService:
    """Workspace-bound application boundary for channel profile operations."""
    def __init__(self, repository, workspace_id: str):
        if not workspace_id.strip(): raise ValueError("workspace_id is required")
        self.repository, self.workspace_id = repository, workspace_id
    def create(self, profile: ChannelProfile): return self.repository.create(self.workspace_id, profile)
    def get(self, profile_id: str): return self.repository.get(self.workspace_id, profile_id)
    def list(self): return self.repository.list(self.workspace_id)
    def update(self, profile: ChannelProfile): return self.repository.update(self.workspace_id, profile)
    def delete(self, profile_id: str): return self.repository.delete(self.workspace_id, profile_id)
    def duplicate(self, profile_id: str, name: str | None = None): return self.repository.duplicate(self.workspace_id, profile_id, name)
    def set_default(self, profile_id: str | None): return self.repository.set_default(self.workspace_id, profile_id)
    def get_default(self): return self.repository.get_default(self.workspace_id)
    def import_json(self, value: str): return self.repository.import_json(self.workspace_id, value)
@dataclass(frozen=True)
class DashboardState:
    media_count: int = 0; project_count: int = 0; recent_imports: tuple = (); recent_projects: tuple = (); render_activity: tuple = ()
class AssetReader(Protocol):
    def list_for_workspace(self, workspace_id: str, **kwargs): ...
    def count_for_workspace(self, workspace_id: str, **kwargs): ...
class DesktopApplicationService:
    def __init__(self, assets: AssetReader | None = None, importer=None, workspace_id: str = "", projects=None):
        self.assets, self.importer, self.workspace_id, self.projects = assets, importer, workspace_id, projects
    def dashboard(self) -> DashboardState:
        media = () if self.assets is None or not self.workspace_id else tuple(self.assets.list_for_workspace(self.workspace_id, limit=10))
        media_count = 0 if self.assets is None or not self.workspace_id else self.assets.count_for_workspace(self.workspace_id)
        projects = () if self.projects is None else tuple(self.projects.recent(10, self.workspace_id))
        project_count = 0 if self.projects is None else len(tuple(self.projects.list(self.workspace_id)))
        return DashboardState(media_count, project_count, media, projects)
    def media_library(self, search: str = "", media_type: str | None = None):
        if self.assets is None or not self.workspace_id: return ()
        return tuple(self.assets.search(self.workspace_id, text=search or None, media_type=media_type))
    def import_many(self, sources: tuple[Path, ...]):
        if self.importer is None: raise RuntimeError("Media import is not configured")
        return tuple(self.importer.import_file(source) for source in sources)
    def plan_export(self, request: ExportRequest): return plan_export(request)
