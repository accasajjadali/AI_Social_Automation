from uuid import uuid4
from app.database.models import PublishProjectItem
class PublishProjectItemRepository:
 def __init__(self,sessions):self.sessions=sessions
 def create(self,publish_project_id,platform,platform_upload_id,session=None,commit=True):
  if platform not in {"youtube","facebook","instagram","tiktok"}:raise ValueError("Unsupported platform")
  if session is not None:
   item=PublishProjectItem(id=str(uuid4()),publish_project_id=publish_project_id,platform=platform,platform_upload_id=platform_upload_id);session.add(item);session.flush();return item
  with self.sessions() as s:item=PublishProjectItem(id=str(uuid4()),publish_project_id=publish_project_id,platform=platform,platform_upload_id=platform_upload_id);s.add(item);s.commit();s.refresh(item);return item
 def get_by_id(self,id):
  with self.sessions() as s:return s.get(PublishProjectItem,id)
 def list_for_project(self,publish_project_id):
  with self.sessions() as s:return s.query(PublishProjectItem).filter_by(publish_project_id=publish_project_id).all()
 def find_by_project_and_platform(self,publish_project_id,platform):
  with self.sessions() as s:return s.query(PublishProjectItem).filter_by(publish_project_id=publish_project_id,platform=platform).all()
 def count_for_project(self,publish_project_id):return len(self.list_for_project(publish_project_id))
