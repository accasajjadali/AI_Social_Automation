from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import or_
from app.database.models import MediaAsset

class MediaAssetRepository:
 def __init__(self,sessions): self.sessions=sessions
 def create_asset(self,item,session=None,commit=True):
  if not item.id:item.id=str(uuid4())
  if session is not None:
   session.add(item);session.flush();return item
  with self.sessions() as s:
   s.add(item);s.commit();s.refresh(item);return item
 def create(self,session=None,commit=True,**data):
  if session is not None:
   item=MediaAsset(id=str(uuid4()),**data);session.add(item);session.flush();return item
  with self.sessions() as s:
   item=MediaAsset(id=str(uuid4()),**data);s.add(item);s.commit();s.refresh(item);return item
 def get_by_id(self,workspace_id,id,include_deleted=False):
  with self.sessions() as s:
   q=s.query(MediaAsset).filter_by(workspace_id=workspace_id,id=id)
   if not include_deleted:q=q.filter(MediaAsset.deleted_at.is_(None))
   return q.one_or_none()
 def get_active_by_id(self,w,id): return self.get_by_id(w,id)
 def get_by_content_hash(self,w,digest,include_deleted=False):
  with self.sessions() as s:
   q=s.query(MediaAsset).filter_by(workspace_id=w,content_hash=digest)
   if not include_deleted:q=q.filter(MediaAsset.status=="active",MediaAsset.deleted_at.is_(None))
   return q.first()
 def get_by_canonical_path(self,w,path,include_deleted=False):
  with self.sessions() as s:
   q=s.query(MediaAsset).filter_by(workspace_id=w,canonical_path=path)
   if not include_deleted:q=q.filter(MediaAsset.deleted_at.is_(None))
   return q.first()
 def list_for_workspace(self,w,include_deleted=False,offset=0,limit=100):
  with self.sessions() as s:
   q=s.query(MediaAsset).filter_by(workspace_id=w)
   if not include_deleted:q=q.filter(MediaAsset.deleted_at.is_(None))
   return q.order_by(MediaAsset.created_at.desc(),MediaAsset.id.desc()).offset(offset).limit(limit).all()
 def count_for_workspace(self,w,include_deleted=False): return len(self.list_for_workspace(w,include_deleted,0,100000))
 def _save(self,item):
  with self.sessions() as s:s.merge(item);s.commit()
 def update_metadata(self,w,id,**data):
  item=self.get_by_id(w,id,True)
  if item:
   for key,value in data.items(): setattr(item,key,value)
   self._save(item)
  return item
 def update_user_fields(self,w,id,**data): return self.update_metadata(w,id,**data)
 def mark_missing(self,w,id): return self.update_metadata(w,id,status="missing")
 def restore_active(self,w,id): return self.update_metadata(w,id,status="active",deleted_at=None)
 def soft_delete(self,w,id): return self.update_metadata(w,id,status="deleted",deleted_at=datetime.now(timezone.utc))
 def search(self,w,text=None,media_type=None,status=None,extension=None,content_hash=None,offset=0,limit=100,**ranges):
  with self.sessions() as s:
   q=s.query(MediaAsset).filter_by(workspace_id=w).filter(MediaAsset.deleted_at.is_(None))
   if text:q=q.filter(or_(MediaAsset.filename.contains(text),MediaAsset.title.contains(text)))
   for key,value in (("media_type",media_type),("status",status),("extension",extension),("content_hash",content_hash)):
    if value:q=q.filter_by(**{key:value})
   return q.order_by(MediaAsset.created_at.desc(),MediaAsset.id.desc()).offset(offset).limit(limit).all()
