from uuid import uuid4
from app.database.models import InstagramUpload
class InstagramUploadRepository:
 def __init__(self,sessions):self.sessions=sessions
 def create(self,session=None,commit=True,**d):
  if session is not None:
   x=InstagramUpload(id=str(uuid4()),**d);session.add(x);session.flush();return x
  with self.sessions() as s:x=InstagramUpload(id=str(uuid4()),**d);s.add(x);s.commit();s.refresh(x);return x
 def get(self,w,id):
  with self.sessions() as s:return s.query(InstagramUpload).filter_by(workspace_id=w,id=id).one_or_none()
 def get_any(self,id):
  with self.sessions() as s:return s.get(InstagramUpload,id)
 def list(self,w,account=None,status=None,limit=100):
  with self.sessions() as s:
   q=s.query(InstagramUpload).filter_by(workspace_id=w)
   if account:q=q.filter_by(social_account_id=account)
   if status:q=q.filter_by(upload_status=status)
   return q.limit(limit).all()
 def save(self,x):
  with self.sessions() as s:s.merge(x);s.commit()
 def cancel(self,w,id):
  x=self.get(w,id)
  if not x:raise ValueError("Upload not found")
  if x.upload_status=="completed":raise ValueError("Completed uploads cannot be cancelled")
  x.upload_status="cancelled";self.save(x);return x
