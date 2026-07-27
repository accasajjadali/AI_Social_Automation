import json,mimetypes,time
from datetime import datetime,timezone
from pathlib import Path
from app.services.permissions import require_workspace
class YouTubeUploadService:
 def __init__(self,repo,services):self.repo,self.services=repo,services
 def queue(self,user,ws,account,path,title,description="",tags=None,privacy="private",thumbnail=None,project=None,enqueue=True):
  require_workspace(self.services.workspaces,user,ws,"manager")
  if account.platform!="youtube" or account.status!="connected":raise ValueError("account is not connected")
  file=Path(path)
  if not file.is_file():raise ValueError("video file was not found")
  if file.stat().st_size<=0 or file.suffix.lower() not in self.services.settings.supported_video_extensions:raise ValueError("video file is invalid")
  if not title.strip() or len(title.strip())>100:raise ValueError("video title is invalid")
  if privacy not in {"private","unlisted","public"}:raise ValueError("privacy setting is invalid")
  if thumbnail and (not Path(thumbnail).is_file() or Path(thumbnail).suffix.lower() not in {".jpg",".jpeg",".png"} or Path(thumbnail).stat().st_size>2*1024*1024):raise ValueError("thumbnail is invalid")
  clean_tags=[]
  for tag in tags or []:
   tag=tag.strip()
   if tag and tag not in clean_tags:clean_tags.append(tag)
  item=self.repo.create(workspace_id=ws.id,project_id=project.id if project else None,social_account_id=account.id,local_video_path=str(file),local_thumbnail_path=str(thumbnail) if thumbnail else None,title=title.strip(),description=description.strip(),tags_json=json.dumps(clean_tags),category_id=self.services.settings.youtube_default_category_id,privacy_status=privacy,file_size_bytes=file.stat().st_size,max_attempts=self.services.settings.youtube_upload_max_attempts,upload_status="queued")
  if not enqueue:return item,None
  job=self.services.queue.enqueue(user,ws,"youtube_upload_video",{"workspace_id":ws.id,"social_account_id":account.id,"youtube_upload_id":item.id},project);item.job_id=job.id;self.repo.save(item);return item,job
 def perform(self,upload_id):
  from google.oauth2.credentials import Credentials
  from google.auth.transport.requests import Request
  from googleapiclient.discovery import build
  from googleapiclient.http import MediaFileUpload
  upload=self.repo.get_any(upload_id)
  if not upload:raise ValueError("upload record was not found")
  account=self.services.accounts.get(upload.workspace_id,upload.social_account_id)
  if not account or account.status!="connected" or not account.channel_id:raise ValueError("account is not connected")
  credentials=Credentials.from_authorized_user_info(self.services.credential_store.load(account.id))
  if credentials.expired and credentials.refresh_token:credentials.refresh(Request());self.services.credential_store.save(account.id,"youtube",json.loads(credentials.to_json()),self.services.settings.youtube_oauth_scopes)
  client=build("youtube","v3",credentials=credentials,cache_discovery=False);channels=client.channels().list(part="id",mine=True).execute().get("items",[])
  if not channels or channels[0].get("id")!=account.channel_id:raise ValueError("authenticated channel does not match the connected SocialAccount; reconnect the intended channel")
  path=Path(upload.local_video_path)
  if not path.is_file():raise ValueError("video file was not found")
  upload.upload_status="uploading";upload.attempt_count+=1;self.repo.save(upload)
  body={"snippet":{"title":upload.title,"description":upload.description,"tags":json.loads(upload.tags_json),"categoryId":upload.category_id},"status":{"privacyStatus":upload.privacy_status,"selfDeclaredMadeForKids":False,"embeddable":True}}
  request=client.videos().insert(part="snippet,status",body=body,media_body=MediaFileUpload(str(path),resumable=True,chunksize=self.services.settings.youtube_upload_chunk_size))
  response=None
  while response is None:
   status,response=request.next_chunk()
   if status:
    progress=int(status.progress()*100)
    if progress-upload.upload_progress>=self.services.settings.youtube_upload_progress_step or progress==100:upload.upload_progress=progress;upload.bytes_uploaded=int(path.stat().st_size*status.progress());self.repo.save(upload)
  video_id=response.get("id")
  if not video_id:raise ValueError("YouTube did not return a video ID")
  upload.youtube_video_id=video_id;upload.youtube_video_url=f"https://www.youtube.com/watch?v={video_id}";upload.youtube_privacy_status=response.get("status",{}).get("privacyStatus",upload.privacy_status);upload.upload_status="uploaded";upload.upload_progress=100
  if upload.local_thumbnail_path:
   try:client.thumbnails().set(videoId=video_id,media_body=MediaFileUpload(upload.local_thumbnail_path,resumable=False)).execute()
   except Exception:upload.safe_error_message="Video uploaded; thumbnail could not be applied."
  upload.upload_status="completed";upload.completed_at=datetime.now(timezone.utc);self.repo.save(upload);return upload
 def retry(self,user,ws,upload_id):
  require_workspace(self.services.workspaces,user,ws,"manager");upload=self.repo.get(ws.id,upload_id)
  if not upload or upload.upload_status not in {"failed","interrupted"}:raise ValueError("Only failed or interrupted uploads can be retried")
  if not Path(upload.local_video_path).is_file():raise ValueError("video file was not found")
  account=self.services.accounts.get(ws.id,upload.social_account_id)
  if not account or account.status!="connected":raise ValueError("account is not connected")
  upload.upload_status="queued";upload.safe_error_message=None;self.repo.save(upload)
  job=self.services.queue.enqueue(user,ws,"youtube_upload_video",{"workspace_id":ws.id,"social_account_id":account.id,"youtube_upload_id":upload.id});upload.job_id=job.id;self.repo.save(upload);return upload,job
 def schedule(self,user,ws,account,path,title,publish_at,timezone_name,project,description="",tags=None,privacy="private",thumbnail=None):
  from datetime import datetime,timezone
  from zoneinfo import ZoneInfo
  from app.services.schedules import ScheduleService
  try:zone=ZoneInfo(timezone_name)
  except Exception:raise ValueError(f"Invalid IANA timezone: {timezone_name}")
  when=datetime.strptime(publish_at,"%Y-%m-%d %H:%M").replace(tzinfo=zone).astimezone(timezone.utc)
  if when<=datetime.now(timezone.utc):raise ValueError("scheduled publish time must be in the future")
  upload,unused=self.queue(user,ws,account,path,title,description,tags,privacy,thumbnail,project,False)
  upload.upload_status="pending";upload.job_id=None;self.repo.save(upload)
  schedule=self.services.schedule_service.create_once(user,ws,project,f"YouTube: {upload.title}",timezone_name,publish_at,"youtube_upload_video",{"workspace_id":ws.id,"social_account_id":account.id,"youtube_upload_id":upload.id},account,description)
  upload.schedule_id=schedule.id;self.repo.save(upload)
  schedule.youtube_upload_id=upload.id;self.services.schedules.save(schedule)
  return upload,schedule
