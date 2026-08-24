from datetime import datetime,timezone
from pathlib import Path
from app.services.permissions import require_workspace
class InstagramUploadService:
 def __init__(self,repo,services,transport=None):self.repo,self.services,self.transport=repo,services,transport
 def _payload(self,x):return {"workspace_id":x.workspace_id,"social_account_id":x.social_account_id,"instagram_upload_id":x.id}
 def queue(self,user,ws,account,path,caption,project=None,enqueue=True):
  require_workspace(self.services.workspaces,user,ws,"manager")
  if account.workspace_id!=ws.id or account.platform!="instagram" or account.status!="connected" or getattr(account,"account_type","business").lower()!="business":raise ValueError("Connected Instagram Business account is required")
  p=Path(path);caption=caption.strip()
  if not p.is_file():raise ValueError("video file was not found")
  if p.stat().st_size<=0 or p.suffix.lower() not in self.services.settings.supported_video_extensions:raise ValueError("video file is invalid")
  if not caption or len(caption)>2200:raise ValueError("Instagram caption is invalid")
  x=self.repo.create(workspace_id=ws.id,project_id=project.id if project else None,social_account_id=account.id,local_video_path=str(p),caption=caption,max_attempts=self.services.settings.youtube_upload_max_attempts,upload_status="queued")
  if not enqueue:return x,None
  j=self.services.queue.enqueue(user,ws,"instagram_upload_video",self._payload(x),project);x.job_id=j.id;self.repo.save(x);return x,j
 def _graph(self,account,x,token):
  if self.transport is None:raise RuntimeError("Instagram Graph client is not configured")
  destination=getattr(account,"account_identifier",None)
  if not destination:raise ValueError("Instagram Professional account identifier is unavailable")
  return self.transport.publish_instagram_reel(destination,Path(x.local_video_path),x.caption,token)
 def perform(self,id):
  x=self.repo.get_any(id)
  if not x:raise ValueError("upload record was not found")
  a=self.services.accounts.get(x.workspace_id,x.social_account_id)
  if not a or a.platform!="instagram" or a.status!="connected":raise ValueError("Connected Instagram Business account is required")
  credentials=self.services.credential_store.load(a.id);token=credentials.get("access_token") if isinstance(credentials,dict) else None
  if not token:raise ValueError("Instagram credentials are unavailable")
  x.upload_status="uploading";x.attempt_count+=1;self.repo.save(x)
  try:r=self._graph(a,x,token)
  except Exception:x.upload_status="failed";x.safe_error_message="Instagram Reel upload could not be completed.";x.failed_at=datetime.now(timezone.utc);self.repo.save(x);raise
  media_id=r.get("id") if isinstance(r,dict) else None
  if not media_id:raise ValueError("Instagram did not return a media ID")
  x.instagram_media_id=str(media_id);x.instagram_permalink=r.get("permalink");x.upload_status="completed";x.upload_progress=100;x.completed_at=datetime.now(timezone.utc);self.repo.save(x);return x
 def retry(self,user,ws,id):
  require_workspace(self.services.workspaces,user,ws,"manager");x=self.repo.get(ws.id,id)
  if not x or x.upload_status not in {"failed","interrupted"}:raise ValueError("Only failed or interrupted uploads can be retried")
  if not Path(x.local_video_path).is_file():raise ValueError("video file was not found")
  x.upload_status="queued";self.repo.save(x);j=self.services.queue.enqueue(user,ws,"instagram_upload_video",self._payload(x));x.job_id=j.id;self.repo.save(x);return x,j
 def schedule(self,user,ws,account,path,caption,publish_at,timezone_name,project):
  from datetime import datetime
  from zoneinfo import ZoneInfo
  try:zone=ZoneInfo(timezone_name)
  except Exception:raise ValueError(f"Invalid IANA timezone: {timezone_name}")
  if datetime.strptime(publish_at,"%Y-%m-%d %H:%M").replace(tzinfo=zone).astimezone(timezone.utc)<=datetime.now(timezone.utc):raise ValueError("scheduled publish time must be in the future")
  x,_=self.queue(user,ws,account,path,caption,project,False);x.upload_status="pending";self.repo.save(x)
  schedule=self.services.schedule_service.create_once(user,ws,project,"Instagram Reel",timezone_name,publish_at,"instagram_upload_video",self._payload(x),account,caption);x.schedule_id=schedule.id;self.repo.save(x);return x,schedule
