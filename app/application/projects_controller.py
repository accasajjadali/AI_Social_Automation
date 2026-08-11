"""Qt-free project management list/selection controller."""
from dataclasses import dataclass
from app.domain.editing import FrameRate, Project, Timeline
@dataclass(frozen=True)
class ProjectListState:
    projects:tuple;selected_id:str|None=None
class ProjectListController:
    def __init__(self,repository,workspace_id=None):self.repository=repository;self.workspace_id=workspace_id;self.selected_id=None
    def refresh(self):
        projects=tuple(self.repository.list(self.workspace_id))
        if self.selected_id not in {getattr(project, "id", project) for project in projects}: self.selected_id=None
        return ProjectListState(projects,self.selected_id)
    def recent(self,limit=10):return tuple(self.repository.recent(limit,self.workspace_id))
    def select(self,project_id):self.selected_id=project_id
    def open_selected(self):
        if not self.selected_id: raise ValueError("Select a project first")
        project=self.repository.load(self.selected_id)
        if project is None: raise ValueError("Selected project is unavailable")
        return project
    def rename_selected(self,name):
        if not self.selected_id: raise ValueError("Select a project first")
        self.repository.rename(self.selected_id,name)
        return self.open_selected()
    def duplicate_selected(self,name=None):
        if not self.selected_id: raise ValueError("Select a project first")
        project=self.repository.duplicate(self.selected_id,name);self.selected_id=project.id;return project
    def delete_selected(self):
        if not self.selected_id: raise ValueError("Select a project first")
        self.repository.delete(self.selected_id);self.selected_id=None;return True

class ProjectCreationController:
    def __init__(self,repository,workspace_id=None): self.repository=repository;self.workspace_id=workspace_id
    def create(self,name,frame_rate=24):
        if not isinstance(name,str) or not name.strip(): raise ValueError("Project name is required")
        rate=FrameRate.from_value(frame_rate)
        if any(record.name.casefold()==name.strip().casefold() for record in self.repository.list(self.workspace_id)): raise ValueError("A project with this name already exists")
        project=Project(name.strip(),Timeline(rate,0))
        return self.repository.save(project,self.workspace_id)
