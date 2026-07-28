from uuid import uuid4
from app.database.models import TikTokUpload
class TikTokUploadRepository:
 def __init__(self,s):self.s=s
 def create(self,session=None,commit=True,**d):
  if session is not None:
   x=TikTokUpload(id=str(uuid4()),**d);session.add(x);session.flush();return x
  with self.s() as s:x=TikTokUpload(id=str(uuid4()),**d);s.add(x);s.commit();s.refresh(x);return x
 def get(self,w,id):
  with self.s() as s:return s.query(TikTokUpload).filter_by(workspace_id=w,id=id).one_or_none()
 def list(self,w,limit=100):
  with self.s() as s:return s.query(TikTokUpload).filter_by(workspace_id=w).limit(limit).all()
 def by_schedule(self,w,schedule_id):
  with self.s() as s:return s.query(TikTokUpload).filter_by(workspace_id=w,schedule_id=schedule_id).one_or_none()
 def save(self,x):
  with self.s() as s:s.merge(x);s.commit()
 def update_progress(self,w,id,progress):
  x=self.get(w,id)
  if x:x.progress=progress;self.save(x)
  return x
 def complete(self,w,id,publish_id,video_id=None,share_url=None):
  x=self.get(w,id)
  if x:x.status="completed";x.progress=100;x.tiktok_publish_id=publish_id;x.tiktok_video_id=video_id;x.tiktok_share_url=share_url;self.save(x)
  return x
 def fail(self,w,id,message):
  x=self.get(w,id)
  if x:x.status="failed";x.safe_error=message;self.save(x)
  return x
