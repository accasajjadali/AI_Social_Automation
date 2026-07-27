from uuid import uuid4
from app.database.models import Project, Workspace
class ProjectRepository:
    def __init__(self,sessions):self.sessions=sessions
    def create(self,workspace_id,name,slug,description=None):
        with self.sessions() as s:
            item=Project(id=str(uuid4()),workspace_id=workspace_id,name=name,slug=slug,description=description);s.add(item);s.commit();return item
    def resolve(self,workspace_id,value):
        with self.sessions() as s:return s.get(Project,value) or s.query(Project).filter_by(workspace_id=workspace_id,slug=value).one_or_none()
    def list(self,workspace_id):
        with self.sessions() as s:return s.query(Project).filter_by(workspace_id=workspace_id).all()
    def active(self,id,value):
            with self.sessions() as s:item=s.get(Project,id);item.is_active=value;s.commit();return item
    def by_id(self,id):
        with self.sessions() as s:
            item=s.get(Project,id)
            if not item:return None
            item.workspace_slug = s.get(Workspace, item.workspace_id).slug
            return item
