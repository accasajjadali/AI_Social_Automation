import json
from datetime import datetime, timedelta, timezone
from app.queueing.enums import JobPriority,JobStatus,transition
from app.queueing.models import NoopPayload,ValidateContentPayload,ScanProjectPayload,ValidateAccountPayload,ScheduledPublishPlaceholderPayload,VerifyYouTubeConnectionPayload,YouTubeUploadPayload,YouTubePostUploadPayload,FacebookUploadPayload,InstagramUploadPayload,TikTokUploadPayload
from app.queueing.retry import retry_at
from app.services.permissions import require_workspace
PAYLOADS={"noop":NoopPayload,"validate_content":ValidateContentPayload,"scan_project":ScanProjectPayload,"validate_account":ValidateAccountPayload,"scheduled_publish_placeholder":ScheduledPublishPlaceholderPayload,"verify_youtube_connection":VerifyYouTubeConnectionPayload,"youtube_upload_video":YouTubeUploadPayload,"youtube_upload_thumbnail":YouTubePostUploadPayload,"youtube_upload_playlists":YouTubePostUploadPayload,"facebook_upload_video":FacebookUploadPayload,"instagram_upload_video":InstagramUploadPayload,"tiktok_upload_video":TikTokUploadPayload}
class JobQueueService:
 def __init__(self,jobs,services,settings):self.jobs,self.services,self.settings=jobs,services,settings
 def enqueue(self,user,workspace,job_type,payload,project=None,content=None,priority=None,max_attempts=None):
  require_workspace(self.services.workspaces,user,workspace,"member")
  if job_type not in PAYLOADS:raise ValueError("Unsupported job type")
  data=PAYLOADS[job_type].model_validate(payload).model_dump()
  if project and project.workspace_id!=workspace.id:raise ValueError("Project ownership mismatch")
  if content and (content.workspace_id!=workspace.id or (project and content.project_id!=project.id)):raise ValueError("Content ownership mismatch")
  if job_type=="validate_content":content=self.services.assets.get(data["content_asset_id"]);project=self.services.projects.resolve(workspace.id,content.project_id)
  if job_type=="scan_project" and (data["workspace_id"]!=workspace.id or not project or data["project_id"]!=project.id):raise ValueError("Scan ownership mismatch")
  if job_type=="validate_account" and not self.services.accounts.get(workspace.id,data["account_id"]):raise ValueError("Account ownership mismatch")
  value=JobPriority[priority or self.settings.default_priority].value
  item=self.jobs.create(workspace.id,project.id if project else None,content.id if content else None,user.id,job_type,value,data,max_attempts or self.settings.default_max_attempts,datetime.now(timezone.utc))
  self.services.audit.record("job.enqueued",item.id,{"job_type":job_type},user_id=user.id,workspace_id=workspace.id,project_id=item.project_id);return item
 def get(self,user,id):
  item=self.jobs.get(id)
  if not item:raise ValueError("Job not found")
  require_workspace(self.services.workspaces,user,self.services.workspaces.resolve(item.workspace_id),"viewer");return item
 def cancel(self,user,id):
  item=self.get(user,id);require_workspace(self.services.workspaces,user,self.services.workspaces.resolve(item.workspace_id),"manager");transition(item.status,JobStatus.cancelled);item.status=JobStatus.cancelled.value;item.cancelled_at=datetime.now(timezone.utc);self.jobs.save(item);return item
 def retry_failed(self,user,id):
  item=self.get(user,id);require_workspace(self.services.workspaces,user,self.services.workspaces.resolve(item.workspace_id),"manager");transition(item.status,JobStatus.pending);item.status="pending";item.available_at=datetime.now(timezone.utc);item.last_error=None;self.jobs.save(item);return item
 def promote_retries(self,now=None):
  now=now or datetime.now(timezone.utc)
  for item in self.jobs.list(status="retry_wait",limit=10000):
   if item.available_at<=now:transition(item.status,JobStatus.pending);item.status="pending";self.jobs.save(item)
 def recover_stale(self,now=None):
  now=now or datetime.now(timezone.utc);result=[]
  for item in self.jobs.list(status="running",limit=10000):
   if item.locked_at and item.locked_at+timedelta(seconds=self.settings.stale_job_timeout_seconds)<now:
    item.status="pending" if item.attempts<item.max_attempts else "failed";item.locked_at=item.locked_by=None;item.failed_at=now if item.status=="failed" else None;self.jobs.save(item);result.append(item)
  return result
 def complete(self,item,result):item.status="completed";item.result_json=json.dumps(result);item.completed_at=datetime.now(timezone.utc);item.locked_at=item.locked_by=None;self.jobs.save(item)
 def fail(self,item,error,permanent=False):
  now=datetime.now(timezone.utc);item.last_error=str(error)[:500];item.error_type=type(error).__name__;item.locked_at=item.locked_by=None
  if permanent or item.attempts>=item.max_attempts:item.status="failed";item.failed_at=now
  else:item.status="retry_wait";item.available_at=retry_at(now,item.attempts,self.settings.retry_base_delay_seconds,self.settings.retry_max_delay_seconds)
  self.jobs.save(item)
