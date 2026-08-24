import json
from datetime import datetime, timezone
from pathlib import Path
from app.services.permissions import require_workspace


THUMBNAIL_EXTENSIONS={".jpg", ".jpeg", ".png"}
SAFE_THUMBNAIL_WARNING="Video uploaded; thumbnail could not be applied."
SAFE_PLAYLIST_WARNING="Video uploaded; one or more playlist entries could not be applied."


class YouTubeUploadService:
 def __init__(self,repo,services):self.repo,self.services=repo,services
 def _thumbnail(self,value):
  if not value or not str(value).strip():return None
  path=Path(str(value).strip())
  if not path.is_file() or path.suffix.lower() not in THUMBNAIL_EXTENSIONS or path.stat().st_size>2*1024*1024:raise ValueError("thumbnail is invalid")
  return path
 def _playlists(self,values):
  clean=[]
  for value in values or []:
   value=str(value).strip()
   if value and value not in clean:clean.append(value)
  return clean
 def _payload(self,upload):return {"workspace_id":upload.workspace_id,"social_account_id":upload.social_account_id,"youtube_upload_id":upload.id}
 def queue(self,user,ws,account,path,title,description="",tags=None,privacy="private",thumbnail=None,project=None,enqueue=True,playlists=None,made_for_kids=False):
  require_workspace(self.services.workspaces,user,ws,"manager")
  if account.platform!="youtube" or account.status!="connected":raise ValueError("account is not connected")
  file=Path(path)
  if not file.is_file():raise ValueError("video file was not found")
  if file.stat().st_size<=0 or file.suffix.lower() not in self.services.settings.supported_video_extensions:raise ValueError("video file is invalid")
  if not title.strip() or len(title.strip())>100:raise ValueError("video title is invalid")
  if privacy not in {"private","unlisted","public"}:raise ValueError("privacy setting is invalid")
  if not isinstance(made_for_kids,bool):raise ValueError("made-for-kids setting must be boolean")
  thumbnail_path=self._thumbnail(thumbnail);playlist_ids=self._playlists(playlists);clean_tags=[]
  for tag in tags or []:
   tag=tag.strip()
   if tag and tag not in clean_tags:clean_tags.append(tag)
  item=self.repo.create(workspace_id=ws.id,project_id=project.id if project else None,social_account_id=account.id,local_video_path=str(file),local_thumbnail_path=str(thumbnail_path) if thumbnail_path else None,thumbnail_status="pending" if thumbnail_path else "not_requested",playlist_ids_json=json.dumps(playlist_ids),playlist_results_json=json.dumps({item:{"status":"pending"} for item in playlist_ids}),title=title.strip(),description=description.strip(),tags_json=json.dumps(clean_tags),category_id=self.services.settings.youtube_default_category_id,privacy_status=privacy,made_for_kids=made_for_kids,file_size_bytes=file.stat().st_size,max_attempts=self.services.settings.youtube_upload_max_attempts,upload_status="queued")
  if not enqueue:return item,None
  job=self.services.queue.enqueue(user,ws,"youtube_upload_video",self._payload(item),project);item.job_id=job.id;self.repo.save(item);return item,job
 def _client(self,upload):
  from google.oauth2.credentials import Credentials
  from google.auth.transport.requests import Request
  from googleapiclient.discovery import build
  account=self.services.accounts.get(upload.workspace_id,upload.social_account_id)
  if not account or account.status!="connected" or not account.channel_id:raise ValueError("account is not connected")
  credentials=Credentials.from_authorized_user_info(self.services.credential_store.load(account.id))
  if credentials.expired and credentials.refresh_token:
   credentials.refresh(Request());self.services.credential_store.save(account.id,"youtube",json.loads(credentials.to_json()),self.services.settings.youtube_oauth_scopes)
  client=build("youtube","v3",credentials=credentials,cache_discovery=False);channels=client.channels().list(part="id",mine=True).execute().get("items",[])
  if not channels or channels[0].get("id")!=account.channel_id:raise ValueError("authenticated channel does not match the connected SocialAccount; reconnect the intended channel")
  return client
 def _post_actions(self,upload,client):
  self._perform_thumbnail(upload,client);self._perform_playlists(upload,client);self.repo.save(upload)
 def _perform_thumbnail(self,upload,client):
  if not upload.local_thumbnail_path or upload.thumbnail_status=="completed":return
  path=self._thumbnail(upload.local_thumbnail_path)
  if not upload.youtube_video_id:raise ValueError("YouTube video ID is required for thumbnail upload")
  from googleapiclient.http import MediaFileUpload
  try:
   client.thumbnails().set(videoId=upload.youtube_video_id,media_body=MediaFileUpload(str(path),resumable=False)).execute();upload.thumbnail_status="completed";upload.thumbnail_warning=None
  except Exception:
   upload.thumbnail_status="failed";upload.thumbnail_warning=SAFE_THUMBNAIL_WARNING;upload.safe_error_message=SAFE_THUMBNAIL_WARNING
 def _perform_playlists(self,upload,client):
  if not upload.youtube_video_id:return
  results=json.loads(upload.playlist_results_json or "{}")
  for playlist_id in json.loads(upload.playlist_ids_json or "[]"):
   if results.get(playlist_id,{}).get("status")=="completed":continue
   try:
    client.playlistItems().insert(part="snippet",body={"snippet":{"playlistId":playlist_id,"resourceId":{"kind":"youtube#video","videoId":upload.youtube_video_id}}}).execute();results[playlist_id]={"status":"completed"}
   except Exception:results[playlist_id]={"status":"failed","warning":"Playlist entry could not be applied."};upload.safe_error_message=SAFE_PLAYLIST_WARNING
  upload.playlist_results_json=json.dumps(results)
 def perform(self,upload_id):
  from googleapiclient.http import MediaFileUpload
  upload=self.repo.get_any(upload_id)
  if not upload:raise ValueError("upload record was not found")
  if upload.youtube_video_id:
   self._post_actions(upload,self._client(upload));return upload
  client=self._client(upload);path=Path(upload.local_video_path)
  if not path.is_file():raise ValueError("video file was not found")
  upload.upload_status="uploading";upload.attempt_count+=1;self.repo.save(upload)
  body={"snippet":{"title":upload.title,"description":upload.description,"tags":json.loads(upload.tags_json),"categoryId":upload.category_id},"status":{"privacyStatus":upload.privacy_status,"selfDeclaredMadeForKids":upload.made_for_kids,"embeddable":True}}
  request=client.videos().insert(part="snippet,status",body=body,media_body=MediaFileUpload(str(path),resumable=True,chunksize=self.services.settings.youtube_upload_chunk_size));response=None
  while response is None:
   status,response=request.next_chunk()
   if status:
    progress=int(status.progress()*100)
    if progress-upload.upload_progress>=self.services.settings.youtube_upload_progress_step or progress==100:upload.upload_progress=progress;upload.bytes_uploaded=int(path.stat().st_size*status.progress());self.repo.save(upload)
  video_id=response.get("id")
  if not video_id:raise ValueError("YouTube did not return a video ID")
  upload.youtube_video_id=video_id;upload.youtube_video_url=f"https://www.youtube.com/watch?v={video_id}";upload.youtube_privacy_status=response.get("status",{}).get("privacyStatus",upload.privacy_status);upload.upload_status="completed";upload.upload_progress=100;upload.completed_at=datetime.now(timezone.utc)
  self._post_actions(upload,client);return upload
 def _retry_post_action(self,user,ws,upload_id,kind):
  require_workspace(self.services.workspaces,user,ws,"manager");upload=self.repo.get(ws.id,upload_id)
  if not upload or not getattr(upload,"youtube_video_id",None):raise ValueError("Completed YouTube upload is required")
  account=self.services.accounts.get(ws.id,upload.social_account_id)
  if not account or account.status!="connected":raise ValueError("account is not connected")
  if kind=="thumbnail" and upload.thumbnail_status=="completed":raise ValueError("Thumbnail is already completed")
  if kind=="playlists" and not any(value.get("status")=="failed" for value in json.loads(upload.playlist_results_json or "{}").values()):raise ValueError("No failed playlist entries to retry")
  job=self.services.queue.enqueue(user,ws,f"youtube_upload_{kind}",self._payload(upload));return upload,job
 def retry_thumbnail(self,user,ws,upload_id):return self._retry_post_action(user,ws,upload_id,"thumbnail")
 def retry_playlists(self,user,ws,upload_id):return self._retry_post_action(user,ws,upload_id,"playlists")
 def perform_thumbnail(self,upload_id):
  upload=self.repo.get_any(upload_id)
  if not upload:raise ValueError("upload record was not found")
  self._perform_thumbnail(upload,self._client(upload));self.repo.save(upload);return upload
 def perform_playlists(self,upload_id):
  upload=self.repo.get_any(upload_id)
  if not upload:raise ValueError("upload record was not found")
  if not json.loads(upload.playlist_ids_json or "[]"):return upload
  self._perform_playlists(upload,self._client(upload));self.repo.save(upload);return upload
 def retry(self,user,ws,upload_id):
  require_workspace(self.services.workspaces,user,ws,"manager");upload=self.repo.get(ws.id,upload_id)
  if not upload or upload.upload_status not in {"failed","interrupted"}:raise ValueError("Only failed or interrupted uploads can be retried")
  if not Path(upload.local_video_path).is_file():raise ValueError("video file was not found")
  account=self.services.accounts.get(ws.id,upload.social_account_id)
  if not account or account.status!="connected":raise ValueError("account is not connected")
  upload.upload_status="queued";upload.safe_error_message=None;self.repo.save(upload);job=self.services.queue.enqueue(user,ws,"youtube_upload_video",self._payload(upload));upload.job_id=job.id;self.repo.save(upload);return upload,job
 def schedule(self,user,ws,account,path,title,publish_at,timezone_name,project,description="",tags=None,privacy="private",thumbnail=None,playlists=None,made_for_kids=False):
  from zoneinfo import ZoneInfo
  try:zone=ZoneInfo(timezone_name)
  except Exception:raise ValueError(f"Invalid IANA timezone: {timezone_name}")
  when=datetime.strptime(publish_at,"%Y-%m-%d %H:%M").replace(tzinfo=zone).astimezone(timezone.utc)
  if when<=datetime.now(timezone.utc):raise ValueError("scheduled publish time must be in the future")
  playlists=playlists if playlists is not None else getattr(ws,"_youtube_playlists",None)
  upload,unused=self.queue(user,ws,account,path,title,description,tags,privacy,thumbnail,project,False,playlists,made_for_kids);upload.upload_status="pending";upload.job_id=None;self.repo.save(upload)
  schedule=self.services.schedule_service.create_once(user,ws,project,f"YouTube: {upload.title}",timezone_name,publish_at,"youtube_upload_video",self._payload(upload),account,description)
  upload.schedule_id=schedule.id;self.repo.save(upload);schedule.youtube_upload_id=upload.id;self.services.schedules.save(schedule);return upload,schedule
