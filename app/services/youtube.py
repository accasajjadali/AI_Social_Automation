import json
from datetime import datetime,timezone
from pathlib import Path
from app.services.permissions import require_workspace
class YouTubeConnectionService:
 def __init__(self,accounts,workspaces,store,settings):self.accounts,self.workspaces,self.store,self.settings=accounts,workspaces,store,settings
 def _account(self,user,ws,id,manage=True):
  require_workspace(self.workspaces,user,ws,"manager" if manage else "viewer");item=self.accounts.get(ws.id,id)
  if not item:raise ValueError("Account not found in workspace")
  if item.platform!="youtube":raise ValueError("Account is not a YouTube account")
  return item
 def connect(self,user,ws,id,client_path,port=None):
  account=self._account(user,ws,id);path=Path(client_path)
  if not path.is_file():raise ValueError("OAuth client-secret file was not found")
  try:json.loads(path.read_text(encoding="utf-8"))
  except Exception:raise ValueError("OAuth client-secret JSON is malformed")
  from google_auth_oauthlib.flow import InstalledAppFlow
  flow=InstalledAppFlow.from_client_secrets_file(str(path),self.settings.youtube_oauth_scopes);credentials=flow.run_local_server(port=port or self.settings.youtube_oauth_callback_port)
  self.store.save(account.id,"youtube",json.loads(credentials.to_json()),self.settings.youtube_oauth_scopes);return self.verify(user,ws,id)
 def verify(self,user,ws,id):
  account=self._account(user,ws,id);data=self.store.load(account.id)
  from google.oauth2.credentials import Credentials
  from googleapiclient.discovery import build
  credentials=Credentials.from_authorized_user_info(data);client=build("youtube","v3",credentials=credentials,cache_discovery=False);items=client.channels().list(part="snippet",mine=True).execute().get("items",[])
  if not items:self.accounts.update(ws.id,account.id,status="invalid");raise ValueError("No usable YouTube channel was found")
  channel=items[0];snippet=channel.get("snippet",{});return self.accounts.update(ws.id,account.id,status="connected",is_active=True,channel_id=channel.get("id"),channel_title=snippet.get("title"),channel_handle=snippet.get("customUrl"),channel_thumbnail_url=snippet.get("thumbnails",{}).get("default",{}).get("url"),last_validation_at=datetime.now(timezone.utc))
 def disconnect(self,user,ws,id):
  account=self._account(user,ws,id);self.store.delete(account.id);return self.accounts.update(ws.id,account.id,status="disconnected",is_active=False)
