import json
from uuid import uuid4
from app.database.models import Schedule,ScheduleRun
class ScheduleRepository:
 def __init__(self,sessions):self.sessions=sessions
 def create(self,**data):
  with self.sessions() as s:item=Schedule(id=str(uuid4()),**data);s.add(item);s.commit();s.refresh(item);return item
 def get(self,w,id):
  with self.sessions() as s:return s.query(Schedule).filter_by(workspace_id=w,id=id).one_or_none()
 def list(self,w,project_id=None,status=None,limit=100):
  with self.sessions() as s:
   q=s.query(Schedule).filter_by(workspace_id=w)
   if project_id:q=q.filter_by(project_id=project_id)
   if status:q=q.filter_by(status=status)
   return q.limit(limit).all()
 def due(self,now,limit):
  with self.sessions() as s:return s.query(Schedule).filter(Schedule.status=="active",Schedule.is_active==True,Schedule.next_run_at<=now).order_by(Schedule.next_run_at).limit(limit).all()
 def save(self,item):
  with self.sessions() as s:s.merge(item);s.commit()
 def delete(self,w,id):
  with self.sessions() as s:
   item=s.query(Schedule).filter_by(workspace_id=w,id=id).one_or_none()
   if item:s.delete(item);s.commit()
 def pause(self,w,id):
  item=self.get(w,id);item.status="paused";item.is_active=False;self.save(item);return item
 def resume(self,w,id):
  item=self.get(w,id);item.status="active";item.is_active=True;self.save(item);return item
 def cancel(self,w,id):
  item=self.get(w,id);item.status="cancelled";item.is_active=False;self.save(item);return item
class ScheduleRunRepository:
 def __init__(self,sessions):self.sessions=sessions
 def exists_for_occurrence(self,schedule_id,occurrence):
  with self.sessions() as s:return s.query(ScheduleRun).filter_by(schedule_id=schedule_id,scheduled_occurrence_at=occurrence).first() is not None
 def create_for_occurrence(self,schedule,occurrence,job_id):
  with self.sessions() as s:item=ScheduleRun(id=str(uuid4()),schedule_id=schedule.id,workspace_id=schedule.workspace_id,project_id=schedule.project_id,scheduled_occurrence_at=occurrence,job_id=job_id,youtube_upload_id=getattr(schedule,"youtube_upload_id",None));s.add(item);s.commit();return item
 def save(self,item):
  with self.sessions() as s:s.merge(item);s.commit()
 def delete(self,id):
  with self.sessions() as s:
   item=s.get(ScheduleRun,id)
   if item:s.delete(item);s.commit()
 def get_by_schedule(self,id):
  with self.sessions() as s:return s.query(ScheduleRun).filter_by(schedule_id=id).all()
