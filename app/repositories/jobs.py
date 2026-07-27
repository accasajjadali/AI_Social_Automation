import json
from datetime import datetime
from uuid import uuid4
from sqlalchemy import and_, update
from app.database.models import Job
from app.queueing.enums import JobStatus
class JobRepository:
 def __init__(self,sessions):self.sessions=sessions
 def create(self,workspace_id,project_id,content_asset_id,user_id,job_type,priority,payload,max_attempts,available_at):
  with self.sessions() as s:
   item=Job(id=str(uuid4()),workspace_id=workspace_id,project_id=project_id,content_asset_id=content_asset_id,created_by_user_id=user_id,job_type=job_type,priority=priority,payload_json=json.dumps(payload),max_attempts=max_attempts,available_at=available_at);s.add(item);s.commit();s.refresh(item);return item
 def get(self,id):
  with self.sessions() as s:return s.get(Job,id)
 def list(self,workspace_id=None,project_id=None,status=None,job_type=None,limit=100):
  with self.sessions() as s:
   q=s.query(Job)
   for key,val in (("workspace_id",workspace_id),("project_id",project_id),("status",status),("job_type",job_type)):
    if val:q=q.filter_by(**{key:val})
   return q.order_by(Job.created_at.desc()).limit(limit).all()
 def claim(self,worker_id,now):
  with self.sessions() as s:
   candidate=s.query(Job).filter(Job.status==JobStatus.pending.value,Job.available_at<=now).order_by(Job.priority.desc(),Job.available_at,Job.created_at).first()
   if not candidate:return None
   claimed=s.execute(update(Job).where(and_(Job.id==candidate.id,Job.status==JobStatus.pending.value)).values(status=JobStatus.running.value,locked_by=worker_id,locked_at=now,started_at=now,attempts=Job.attempts+1)).rowcount
   s.commit();return s.get(Job,candidate.id) if claimed else None
 def save(self,job):
  with self.sessions() as s:s.merge(job);s.commit()
