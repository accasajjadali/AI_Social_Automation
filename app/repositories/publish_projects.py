from uuid import uuid4
from app.database.models import PublishProject
class PublishProjectRepository:
 def __init__(self,sessions):self.sessions=sessions
 def create(self,workspace_id,source_media_path,title=None,description=None,status="pending",session=None,commit=True):
  if session is not None:
   item=PublishProject(id=str(uuid4()),workspace_id=workspace_id,source_media_path=source_media_path,title=title,description=description,status=status);session.add(item);session.flush();return item
  with self.sessions() as s:item=PublishProject(id=str(uuid4()),workspace_id=workspace_id,source_media_path=source_media_path,title=title,description=description,status=status);s.add(item);s.commit();s.refresh(item);return item
 def get_by_id(self,workspace_id,id):
  with self.sessions() as s:return s.query(PublishProject).filter_by(workspace_id=workspace_id,id=id).one_or_none()
 def list_for_workspace(self,workspace_id,limit=100):
  with self.sessions() as s:return s.query(PublishProject).filter_by(workspace_id=workspace_id).order_by(PublishProject.created_at.desc()).limit(limit).all()
 def update_status(self,workspace_id,id,status):
  item=self.get_by_id(workspace_id,id)
  if item:item.status=status;self._save(item)
  return item
 def _save(self,item):
  with self.sessions() as s:s.merge(item);s.commit()
