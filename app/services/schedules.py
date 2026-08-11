import json
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from dateutil.rrule import rrulestr
from sqlalchemy.exc import IntegrityError
from app.services.permissions import require_workspace
class ScheduleService:
 def __init__(self,repos,runs,services):self.repos,self.runs,self.services=repos,runs,services
 def _zone(self,name):
  try:return ZoneInfo(name)
  except Exception:raise ValueError(f"Invalid IANA timezone: {name}")
 def _job(self,name):
  from app.queueing.dispatcher import default_registry
  if name not in default_registry().names() and name!="scheduled_publish_placeholder":raise ValueError(f"Unsupported schedule job type: {name}")
 def create_once(self,user,ws,project,name,tz,at,job_type,payload,account=None,description=None):
  if not at:raise ValueError("scheduled_for is required for one-time schedules")
  require_workspace(self.services.workspaces,user,ws,"manager");zone=self._zone(tz);self._job(job_type);local=datetime.strptime(at,"%Y-%m-%d %H:%M").replace(tzinfo=zone);when=local.astimezone(timezone.utc)
  if project.workspace_id!=ws.id:raise ValueError("Project does not belong to workspace")
  if account and account.workspace_id!=ws.id:raise ValueError("Account does not belong to workspace")
  return self.repos.create(workspace_id=ws.id,project_id=project.id,social_account_id=account.id if account else None,name=name,description=description,schedule_type="one_time",timezone=tz,scheduled_for=when,recurrence_rule=None,job_type=job_type,job_payload=json.dumps(payload),next_run_at=when,created_by_user_id=user.id)
 def create_recurring(self,user,ws,project,name,tz,rule,job_type,payload,account=None,description=None):
  if not rule:raise ValueError("recurrence_rule is required for recurring schedules")
  require_workspace(self.services.workspaces,user,ws,"manager");zone=self._zone(tz);self._job(job_type)
  if project.workspace_id!=ws.id:raise ValueError("Project does not belong to workspace")
  if account and account.workspace_id!=ws.id:raise ValueError("Account does not belong to workspace")
  try:next_run=rrulestr(rule,dtstart=datetime.now(zone)).after(datetime.now(zone),inc=True).astimezone(timezone.utc)
  except Exception:raise ValueError(f"Invalid recurrence rule: {rule}")
  return self.repos.create(workspace_id=ws.id,project_id=project.id,social_account_id=account.id if account else None,name=name,description=description,schedule_type="recurring",timezone=tz,scheduled_for=None,recurrence_rule=rule,job_type=job_type,job_payload=json.dumps(payload),next_run_at=next_run,created_by_user_id=user.id)
 def process_due(self,limit,now=None):
  now=now or datetime.now(timezone.utc);done=[]
  for item in self.repos.due(now,limit):
   occurrence=item.next_run_at
   if self.runs.exists_for_occurrence(item.id,occurrence):continue
   ws=self.services.workspaces.resolve(item.workspace_id);project=self.services.projects.resolve(ws.id,item.project_id);user=self.services.users.get(item.created_by_user_id)
   payload=json.loads(item.job_payload)
   if item.job_type=="youtube_upload_video":
    upload_id=payload.get("youtube_upload_id")
    upload=self.services.youtube_uploads.get(ws.id,upload_id) if upload_id else None
    if not upload:raise ValueError("Scheduled YouTube upload record was not found")
    if upload.upload_status=="cancelled":continue
   if item.job_type=="facebook_upload_video":
    facebook_id=payload.get("facebook_upload_id");upload=self.services.facebook_uploads.get(ws.id,facebook_id) if facebook_id else None
    if not upload:raise ValueError("Scheduled Facebook upload record was not found")
    if upload.upload_status=="cancelled":continue
   if item.job_type=="instagram_upload_video":
    instagram_id=payload.get("instagram_upload_id");upload=self.services.instagram_uploads.get(ws.id,instagram_id) if instagram_id else None
    if not upload:raise ValueError("Scheduled Instagram upload record was not found")
    if upload.upload_status=="cancelled":continue
   if item.job_type=="tiktok_upload_video":
    tiktok_id=payload.get("tiktok_upload_id");upload=self.services.tiktok_uploads.get(ws.id,tiktok_id) if tiktok_id else None
    if not upload:raise ValueError("Scheduled TikTok upload record was not found")
    if upload.status in {"cancelled","completed"}:continue
   try:run=self.runs.create_for_occurrence(item,occurrence,None)
   except IntegrityError:continue
   try:job=self.services.queue.enqueue(user,ws,item.job_type,payload,project)
   except Exception:
    self.runs.delete(run.id)
    raise
   run.job_id=job.id;self.runs.save(run)
   if item.job_type in {"youtube_upload_video","facebook_upload_video","instagram_upload_video","tiktok_upload_video"}:
    upload.job_id=job.id
    if item.job_type!="tiktok_upload_video":upload.upload_status="queued"
    if item.job_type=="youtube_upload_video":self.services.youtube_uploads.save(upload)
    elif item.job_type=="facebook_upload_video":self.services.facebook_uploads.save(upload)
    elif item.job_type=="instagram_upload_video":self.services.instagram_uploads.save(upload)
    else:upload.status="queued";self.services.tiktok_uploads.save(upload)
   item.last_enqueued_at=item.last_run_at=now
   if item.schedule_type=="one_time":item.status="completed";item.is_active=False;item.next_run_at=None
   else:item.next_run_at=rrulestr(item.recurrence_rule,dtstart=occurrence.astimezone(ZoneInfo(item.timezone))).after(occurrence.astimezone(ZoneInfo(item.timezone))).astimezone(timezone.utc)
   self.repos.save(item);done.append(item.id)
  return done
