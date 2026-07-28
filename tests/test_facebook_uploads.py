"""Isolated Facebook Page publishing coverage; every API boundary is mocked."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from app.cli import build_parser
from app.services.facebook_uploads import FacebookUploadService
from app.queueing.dispatcher import default_registry

class Repo:
 def __init__(self):self.items={}
 def create(self,**d):
  x=SimpleNamespace(id=f"f{len(self.items)+1}",job_id=None,schedule_id=None,attempt_count=0,upload_progress=0,facebook_video_id=None,facebook_url=None,safe_error_message=None,**d);self.items[x.id]=x;return x
 def get(self,w,id):
  x=self.items.get(id);return x if x and x.workspace_id==w else None
 def get_any(self,id):return self.items.get(id)
 def save(self,x):self.items[x.id]=x
 def cancel(self,w,id):
  x=self.get(w,id)
  if x.upload_status=="completed":raise ValueError("Completed uploads cannot be cancelled")
  x.upload_status="cancelled";return x
class Queue:
 def __init__(self):self.calls=[]
 def enqueue(self,*a):self.calls.append(a);return SimpleNamespace(id=f"j{len(self.calls)}")
@pytest.fixture
def env(tmp_path):
 r=Repo();q=Queue();u=SimpleNamespace(id="u",is_active=True,is_superuser=True);w=SimpleNamespace(id="w");p=SimpleNamespace(id="p",workspace_id="w");a=SimpleNamespace(id="a",workspace_id="w",platform="facebook",status="connected",account_identifier="page-1")
 s=SimpleNamespace(workspaces=SimpleNamespace(),queue=q,settings=SimpleNamespace(supported_video_extensions=[".mp4"],youtube_upload_max_attempts=3),accounts=SimpleNamespace(get=lambda *_:a),credential_store=SimpleNamespace(load=lambda _: {"page_access_token":"token"}))
 v=tmp_path/"video.mp4";v.write_bytes(b"video")
 return SimpleNamespace(service=FacebookUploadService(r,s),repo=r,queue=q,user=u,ws=w,project=p,account=a,video=v)
def queue(env,**kw):return env.service.queue(env.user,env.ws,env.account,env.video," Title "," Caption ",env.project,**kw)
def test_create_and_trim(env):
 x,_=queue(env,enqueue=False);assert x.title=="Title" and x.caption=="Caption"
@pytest.mark.parametrize("name,data,error",[("missing.mp4",None,"not found"),("zero.mp4",b"","invalid"),("bad.txt",b"x","invalid")])
def test_media_validation(env,name,data,error):
 p=env.video.with_name(name)
 if data is not None:p.write_bytes(data)
 with pytest.raises(ValueError,match=error):env.service.queue(env.user,env.ws,env.account,p,"T","C")
def test_directory_rejected(env):
 d=env.video.parent/"dir";d.mkdir()
 with pytest.raises(ValueError):env.service.queue(env.user,env.ws,env.account,d,"T","C")
@pytest.mark.parametrize("platform,status,identifier",[("youtube","connected","p"),("facebook","disconnected","p"),("facebook","connected",None)])
def test_account_validation(env,platform,status,identifier):
 env.account.platform=platform;env.account.status=status;env.account.account_identifier=identifier
 with pytest.raises(ValueError):queue(env)
def test_safe_payload_and_handler(env):
 x,_=queue(env,enqueue=False);payload=env.service._payload(x)
 assert set(payload)=={"workspace_id","social_account_id","facebook_upload_id"} and "token" not in str(payload).lower() and "facebook_upload_video" in default_registry().names()
def test_successful_worker_persists_video_and_url(env,monkeypatch):
 x,_=queue(env,enqueue=False);monkeypatch.setattr(env.service,"_publish",lambda a,i,t:{"id":"vid","permalink_url":"https://facebook.test/v"})
 out=env.service.perform(x.id);assert out.upload_status=="completed" and out.facebook_video_id=="vid" and out.facebook_url.endswith("/v")
def test_malformed_response_rejected(env,monkeypatch):
 x,_=queue(env,enqueue=False);monkeypatch.setattr(env.service,"_publish",lambda *a:{})
 with pytest.raises(ValueError,match="video ID"):env.service.perform(x.id)
def test_failure_is_safe(env,monkeypatch):
 x,_=queue(env,enqueue=False);monkeypatch.setattr(env.service,"_publish",lambda *a:(_ for _ in ()).throw(RuntimeError("access_token=x")))
 with pytest.raises(RuntimeError):env.service.perform(x.id)
 assert x.upload_status=="failed" and "token" not in x.safe_error_message
@pytest.mark.parametrize("status,allowed",[("failed",True),("interrupted",True),("completed",False),("queued",False)])
def test_retry_rules(env,status,allowed):
 x,_=queue(env,enqueue=False);x.upload_status=status
 if allowed:assert env.service.retry(env.user,env.ws,x.id)[1].id=="j1"
 else:
  with pytest.raises(ValueError):env.service.retry(env.user,env.ws,x.id)
def test_retry_missing_file(env):
 x,_=queue(env,enqueue=False);x.upload_status="failed";Path(x.local_video_path).unlink()
 with pytest.raises(ValueError,match="not found"):env.service.retry(env.user,env.ws,x.id)
def test_cancel_rules(env):
 x,_=queue(env,enqueue=False);assert env.repo.cancel(env.ws.id,x.id).upload_status=="cancelled";x.upload_status="completed"
 with pytest.raises(ValueError):env.repo.cancel(env.ws.id,x.id)
@pytest.mark.parametrize("argv",[["facebook","upload","--workspace","w","--account","a","--file","v.mp4","--title","T"],["facebook","schedule","--workspace","w","--project","p","--account","a","--file","v.mp4","--publish-at","2035-01-01 09:00","--timezone","UTC"],["facebook","upload-status","--workspace","w","id"],["facebook","upload-list","--workspace","w"],["facebook","upload-retry","--workspace","w","id"],["facebook","upload-cancel","--workspace","w","id"]])
def test_cli_parsers(argv):assert build_parser().parse_args(argv).command=="facebook"
@pytest.mark.parametrize("title,caption",[("","caption"),("title",""),(" "," caption ")])
def test_meaningful_text_allowed(env,title,caption):assert env.service.queue(env.user,env.ws,env.account,env.video,title,caption,enqueue=False)[0]
def test_blank_text_rejected(env):
 with pytest.raises(ValueError):env.service.queue(env.user,env.ws,env.account,env.video," "," ")
def test_workspace_isolation(env):
 x,_=queue(env,enqueue=False)
 assert env.repo.get("other",x.id) is None
def test_future_schedule_links_same_upload(env):
 env.service.services.schedule_service=SimpleNamespace(create_once=lambda *a,**k:SimpleNamespace(id="schedule-1"))
 item,schedule=env.service.schedule(env.user,env.ws,env.account,env.video,"Title","2035-01-01 09:00","UTC",env.project,"caption")
 assert item.upload_status=="pending" and item.schedule_id==schedule.id
