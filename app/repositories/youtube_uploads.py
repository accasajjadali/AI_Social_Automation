from uuid import uuid4
from app.database.models import YouTubeUpload
class YouTubeUploadRepository:
 def __init__(self,sessions):self.sessions=sessions
 def create(self,session=None,commit=True,**data):
  if session is not None:
   item=YouTubeUpload(id=str(uuid4()),**data);session.add(item);session.flush();return item
  with self.sessions() as s:item=YouTubeUpload(id=str(uuid4()),**data);s.add(item);s.commit();s.refresh(item);return item
 def get(self,w,id):
  with self.sessions() as s:return s.query(YouTubeUpload).filter_by(workspace_id=w,id=id).one_or_none()
 def get_any(self,id):
  with self.sessions() as s:return s.get(YouTubeUpload,id)
 def find_schedule_identity(self,w,schedule_id):
  with self.sessions() as s:return s.query(YouTubeUpload).filter_by(workspace_id=w,schedule_id=schedule_id).one_or_none()
 def list(self,w,account=None,status=None,limit=100):
  with self.sessions() as s:
   q=s.query(YouTubeUpload).filter_by(workspace_id=w)
   if account:q=q.filter_by(social_account_id=account)
   if status:q=q.filter_by(upload_status=status)
   return q.limit(limit).all()
 def save(self,item):
  with self.sessions() as s:s.merge(item);s.commit()
 def cancel(self,w,id):
  item=self.get(w,id)
  if not item:raise ValueError("Upload not found")
  if item.upload_status=="completed":raise ValueError("Completed uploads cannot be cancelled")
  item.upload_status="cancelled" if item.upload_status in {"draft","queued"} else "cancellation_requested";self.save(item);return item
