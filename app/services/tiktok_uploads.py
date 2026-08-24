from pathlib import Path
from app.services.permissions import require_workspace

TIKTOK_CAPTION_MAX_LENGTH=2200
TIKTOK_PRIVACY_LEVELS={"private","friends","public"}

class TikTokUploadService:
 def __init__(self,repository,services):self.repository,self.services=repository,services
 def _boolean(self,value,name):
  if isinstance(value,bool):return value
  if isinstance(value,int) and value in {0,1}:return bool(value)
  if isinstance(value,str) and value.lower() in {"true","false"}:return value.lower()=="true"
  raise ValueError(f"{name} must be a boolean")
 def create(self,user,workspace,account,path,caption="",privacy_level="private",allow_comments=False,allow_duet=False,allow_stitch=False,project=None,user_confirmed=False,music_usage_confirmed=False):
  require_workspace(self.services.workspaces,user,workspace,"manager")
  if not account or account.workspace_id!=workspace.id or account.platform!="tiktok" or account.status!="connected" or not getattr(account,"is_active",True):raise ValueError("Connected TikTok account is required")
  file=Path(path)
  if not file.is_file():raise ValueError("video file was not found")
  if file.stat().st_size<=0 or file.suffix.lower() not in self.services.settings.supported_video_extensions:raise ValueError("video file is invalid")
  caption=caption.strip()
  if len(caption)>TIKTOK_CAPTION_MAX_LENGTH:raise ValueError("TikTok caption is too long")
  if privacy_level not in TIKTOK_PRIVACY_LEVELS:raise ValueError("TikTok privacy is invalid")
  confirmed=self._boolean(user_confirmed,"user_confirmed")
  music_confirmed=self._boolean(music_usage_confirmed,"music_usage_confirmed")
  if not confirmed or not music_confirmed:raise ValueError("TikTok upload and music-usage confirmation are required")
  return self.repository.create(workspace_id=workspace.id,project_id=project.id if project else None,connected_account_id=account.id,local_file_path=str(file),caption=caption,privacy_level=privacy_level,allow_comments=self._boolean(allow_comments,"allow_comments"),allow_duet=self._boolean(allow_duet,"allow_duet"),allow_stitch=self._boolean(allow_stitch,"allow_stitch"),user_confirmed=True,music_usage_confirmed=True,status="queued",progress=0,attempts=0)
 def schedule(self,user,workspace,account,path,caption,publish_at,timezone_name,project,privacy_level="private",allow_comments=False,allow_duet=False,allow_stitch=False,user_confirmed=False,music_usage_confirmed=False):
  from datetime import datetime,timezone
  from zoneinfo import ZoneInfo
  try:zone=ZoneInfo(timezone_name)
  except Exception:raise ValueError(f"Invalid IANA timezone: {timezone_name}")
  if datetime.strptime(publish_at,"%Y-%m-%d %H:%M").replace(tzinfo=zone).astimezone(timezone.utc)<=datetime.now(timezone.utc):raise ValueError("scheduled publish time must be in the future")
  upload=self.create(user,workspace,account,path,caption,privacy_level,allow_comments,allow_duet,allow_stitch,project,user_confirmed,music_usage_confirmed);upload.status="pending";self.repository.save(upload)
  payload={"workspace_id":workspace.id,"social_account_id":account.id,"tiktok_upload_id":upload.id}
  schedule=self.services.schedule_service.create_once(user,workspace,project,"TikTok upload",timezone_name,publish_at,"tiktok_upload_video",payload,account,caption);upload.schedule_id=schedule.id;self.repository.save(upload);return upload,schedule
 def cancel_schedule(self,user,workspace,schedule_id):
  require_workspace(self.services.workspaces,user,workspace,"manager");upload=self.repository.by_schedule(workspace.id,schedule_id)
  if not upload:raise ValueError("TikTok scheduled upload was not found")
  if upload.status=="completed":raise ValueError("Completed uploads cannot be cancelled")
  if upload.status!="cancelled":upload.status="cancelled";self.repository.save(upload)
  self.services.schedules.cancel(workspace.id,schedule_id);return upload
 def retry(self,user,workspace,upload_id):
  require_workspace(self.services.workspaces,user,workspace,"manager");upload=self.repository.get(workspace.id,upload_id)
  if not upload or upload.status not in {"failed","interrupted"}:raise ValueError("Only failed or interrupted uploads can be retried")
  file=Path(upload.local_file_path)
  if not file.is_file() or file.stat().st_size<=0:raise ValueError("video file was not found")
  account=self.services.accounts.get(workspace.id,upload.connected_account_id)
  if not account or account.platform!="tiktok" or account.status!="connected" or not getattr(account,"is_active",True):raise ValueError("Connected TikTok account is required")
  upload.status="queued";upload.safe_error=None;self.repository.save(upload)
  payload={"workspace_id":workspace.id,"social_account_id":account.id,"tiktok_upload_id":upload.id}
  job=self.services.queue.enqueue(user,workspace,"tiktok_upload_video",payload);return upload,job
 def cancel(self,user,workspace,upload_id):
  import json
  require_workspace(self.services.workspaces,user,workspace,"manager");upload=self.repository.get(workspace.id,upload_id)
  if not upload:raise ValueError("TikTok upload was not found")
  account=self.services.accounts.get(workspace.id,upload.connected_account_id)
  if not account or account.platform!="tiktok":raise ValueError("Connected TikTok account is required")
  if upload.status=="completed":raise ValueError("Completed uploads cannot be cancelled")
  if getattr(upload,"schedule_id",None) and upload.status=="pending":return self.cancel_schedule(user,workspace,upload.schedule_id)
  if upload.status=="cancelled":return upload
  if upload.status not in {"queued","failed","interrupted","pending"}:raise ValueError("TikTok upload cannot be cancelled")
  for job in self.services.jobs.list(workspace.id,job_type="tiktok_upload_video",limit=1000):
   try:payload=json.loads(job.payload_json)
   except Exception:continue
   if payload.get("tiktok_upload_id")==upload.id and job.status in {"pending","retry_wait"}:self.services.queue.cancel(user,job.id)
  upload.status="cancelled";upload.safe_error="TikTok upload cancelled locally.";self.repository.save(upload);return upload
