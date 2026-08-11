from uuid import uuid4
from app.database.models import Workspace, WorkspaceMembership

ROLES = {"owner", "admin", "manager", "member", "viewer"}
class WorkspaceRepository:
    def __init__(self, sessions): self.sessions=sessions
    def create(self, name, slug, owner_user_id):
        with self.sessions() as s:
            item=Workspace(id=str(uuid4()),name=name,slug=slug,owner_user_id=owner_user_id); s.add(item); s.add(WorkspaceMembership(id=str(uuid4()),workspace_id=item.id,user_id=owner_user_id,role="owner")); s.commit(); return item
    def resolve(self, value):
        with self.sessions() as s: return s.get(Workspace,value) or s.query(Workspace).filter_by(slug=value).one_or_none()
    def list_for(self, user_id, superuser=False):
        with self.sessions() as s:
            q=s.query(Workspace)
            return q.all() if superuser else q.join(WorkspaceMembership).filter(WorkspaceMembership.user_id==user_id).all()
    def all(self):
        with self.sessions() as s:return s.query(Workspace).all()
    def membership(self, workspace_id,user_id):
        with self.sessions() as s:return s.query(WorkspaceMembership).filter_by(workspace_id=workspace_id,user_id=user_id).one_or_none()
    def members(self,workspace_id):
        with self.sessions() as s:return s.query(WorkspaceMembership).filter_by(workspace_id=workspace_id).all()
    def set_member(self,workspace_id,user_id,role):
        if role not in ROLES: raise ValueError("Unsupported role")
        with self.sessions() as s:
            item=s.query(WorkspaceMembership).filter_by(workspace_id=workspace_id,user_id=user_id).one_or_none()
            if item: item.role=role
            else: item=WorkspaceMembership(id=str(uuid4()),workspace_id=workspace_id,user_id=user_id,role=role);s.add(item)
            s.commit();return item
    def remove_member(self,workspace_id,user_id):
        with self.sessions() as s:
            item=s.query(WorkspaceMembership).filter_by(workspace_id=workspace_id,user_id=user_id).one_or_none()
            if item: s.delete(item);s.commit()
