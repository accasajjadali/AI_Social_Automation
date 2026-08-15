from datetime import datetime,timezone
from pathlib import Path
from app.services.permissions import require_workspace
class FacebookUploadService:
 def __init__(self,repo,services,transport=None):self.repo,self.services,self.transport=repo,services,transport
 def _payload(self,item):return {"workspace_id":item.workspace_id,"social_account_id":item.social_account_id,"facebook_upload_id":item.id}
 def queue(self,user,ws,account,path,title="",caption="",project=None,enqueue=True):
  require_workspace(self.services.workspaces,user,ws,"manager")
  if account.workspace_id!=ws.id:raise ValueError("Account does not belong to workspace")
  if account.platform!="facebook" or account.status!="connected" or not getattr(account,"account_identifier",None):raise ValueError("Connected Facebook Page account is required")
  file=Path(path)
  if not file.is_file():raise ValueError("video file was not found")
  if file.stat().st_size<=0 or file.suffix.lower() not in self.services.settings.supported_video_extensions:raise ValueError("video file is invalid")
  title,caption=title.strip(),caption.strip()
  if not title and not caption:raise ValueError("A Facebook title or caption is required")
  if len(title)>255 or len(caption)>63206:raise ValueError("Facebook title or caption is too long")
  item=self.repo.create(workspace_id=ws.id,project_id=project.id if project else None,social_account_id=account.id,local_video_path=str(file),title=title,caption=caption,max_attempts=self.services.settings.youtube_upload_max_attempts,upload_status="queued")
  if not enqueue:return item,None
  job=self.services.queue.enqueue(user,ws,"facebook_upload_video",self._payload(item),project);item.job_id=job.id;self.repo.save(item);return item,job
 def _publish(self,account,item,token):
  if self.transport is None:raise RuntimeError("Facebook Graph client is not configured")
  return self.transport.publish_facebook_page_video(account.account_identifier,Path(item.local_video_path),item.title,item.caption,token)
 def perform(self,id):
  item=self.repo.get_any(id)
  if not item:raise ValueError("upload record was not found")
  account=self.services.accounts.get(item.workspace_id,item.social_account_id)
  if not account or account.platform!="facebook" or account.status!="connected":raise ValueError("Connected Facebook Page account is required")
  credentials=self.services.credential_store.load(account.id);token=credentials.get("page_access_token") if isinstance(credentials,dict) else None
  if not token:raise ValueError("Facebook Page credentials are unavailable")
  item.upload_status="uploading";item.attempt_count+=1;item.upload_progress=5;self.repo.save(item)
  try:response=self._publish(account,item,token)
  except Exception:
   item.upload_status="failed";item.failed_at=datetime.now(timezone.utc);item.safe_error_message="Facebook video upload could not be completed.";self.repo.save(item);raise
  video_id=response.get("id") if isinstance(response,dict) else None
  if not video_id:raise ValueError("Facebook did not return a video ID")
  item.facebook_video_id=str(video_id);item.facebook_url=response.get("permalink_url") or response.get("url");item.upload_status="completed";item.upload_progress=100;item.completed_at=datetime.now(timezone.utc);self.repo.save(item);return item
 def retry(self,user,ws,id):
  require_workspace(self.services.workspaces,user,ws,"manager");item=self.repo.get(ws.id,id)
  if not item or item.upload_status not in {"failed","interrupted"}:raise ValueError("Only failed or interrupted uploads can be retried")
  if not Path(item.local_video_path).is_file():raise ValueError("video file was not found")
  item.upload_status="queued";item.safe_error_message=None;self.repo.save(item);job=self.services.queue.enqueue(user,ws,"facebook_upload_video",self._payload(item));item.job_id=job.id;self.repo.save(item);return item,job
 def schedule(self,user,ws,account,path,title,publish_at,timezone_name,project,caption=""):
  from datetime import datetime
  from zoneinfo import ZoneInfo
  try:zone=ZoneInfo(timezone_name)
  except Exception:raise ValueError(f"Invalid IANA timezone: {timezone_name}")
  if datetime.strptime(publish_at,"%Y-%m-%d %H:%M").replace(tzinfo=zone).astimezone(timezone.utc)<=datetime.now(timezone.utc):raise ValueError("scheduled publish time must be in the future")
  item,_=self.queue(user,ws,account,path,title,caption,project,False);item.upload_status="pending";self.repo.save(item)
  schedule=self.services.schedule_service.create_once(user,ws,project,f"Facebook: {item.title or item.caption[:32]}",timezone_name,publish_at,"facebook_upload_video",self._payload(item),account,caption);item.schedule_id=schedule.id;self.repo.save(item);return item,schedule
