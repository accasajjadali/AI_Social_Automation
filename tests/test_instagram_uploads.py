from pathlib import Path
from types import SimpleNamespace
import pytest
from app.services.instagram_uploads import InstagramUploadService
from app.queueing.dispatcher import default_registry
class R:
 def __init__(s):s.d={}
 def create(s,**d):
  x=SimpleNamespace(id=f"i{len(s.d)+1}",job_id=None,attempt_count=0,upload_progress=0,instagram_media_id=None,instagram_permalink=None,safe_error_message=None,**d);s.d[x.id]=x;return x
 def get(s,w,id):x=s.d.get(id);return x if x and x.workspace_id==w else None
 def get_any(s,id):return s.d.get(id)
 def save(s,x):s.d[x.id]=x
class Q:
 def __init__(s):s.calls=[]
 def enqueue(s,*a):s.calls.append(a);return SimpleNamespace(id=f"j{len(s.calls)}")
@pytest.fixture
def e(tmp_path):
 r=R();q=Q();u=SimpleNamespace(id="u",is_active=True,is_superuser=True);w=SimpleNamespace(id="w");p=SimpleNamespace(id="p",workspace_id="w");a=SimpleNamespace(id="a",workspace_id="w",platform="instagram",status="connected",account_type="business")
 sv=SimpleNamespace(workspaces=SimpleNamespace(),queue=q,settings=SimpleNamespace(supported_video_extensions=[".mp4"],youtube_upload_max_attempts=3),accounts=SimpleNamespace(get=lambda *_:a),credential_store=SimpleNamespace(load=lambda _:{"access_token":"x"}))
 v=tmp_path/"v.mp4";v.write_bytes(b"x");return SimpleNamespace(s=InstagramUploadService(r,sv),r=r,q=q,u=u,w=w,p=p,a=a,v=v)
def make(e,**k):return e.s.queue(e.u,e.w,e.a,e.v," caption ",e.p,**k)
def test_create_trim(e):assert make(e,enqueue=False)[0].caption=="caption"
@pytest.mark.parametrize("name,data",[("miss.mp4",None),("zero.mp4",b""),("x.txt",b"x")])
def test_file_validation(e,name,data):
 p=e.v.with_name(name)
 if data is not None:p.write_bytes(data)
 with pytest.raises(ValueError):e.s.queue(e.u,e.w,e.a,p,"c")
@pytest.mark.parametrize("platform,status,typ",[("facebook","connected","business"),("instagram","disconnected","business"),("instagram","connected","creator"),("instagram","connected","personal")])
def test_account_rejections(e,platform,status,typ):
 e.a.platform=platform;e.a.status=status;e.a.account_type=typ
 with pytest.raises(ValueError):make(e)
@pytest.mark.parametrize("caption",["", "a"*2201])
def test_caption_limits(e,caption):
 with pytest.raises(ValueError):e.s.queue(e.u,e.w,e.a,e.v,caption)
def test_payload_and_handler(e):
 x,_=make(e,enqueue=False);p=e.s._payload(x);assert set(p)=={"workspace_id","social_account_id","instagram_upload_id"} and "token" not in str(p) and "instagram_upload_video" in default_registry().names()
def test_success(e,monkeypatch):
 x,_=make(e,enqueue=False);monkeypatch.setattr(e.s,"_graph",lambda *a:{"id":"m","permalink":"url"});assert e.s.perform(x.id).instagram_media_id=="m"
def test_malformed(e,monkeypatch):
 x,_=make(e,enqueue=False);monkeypatch.setattr(e.s,"_graph",lambda *a:{})
 with pytest.raises(ValueError):e.s.perform(x.id)
def test_safe_failure(e,monkeypatch):
 x,_=make(e,enqueue=False);monkeypatch.setattr(e.s,"_graph",lambda *a:(_ for _ in ()).throw(RuntimeError()))
 with pytest.raises(RuntimeError):e.s.perform(x.id)
 assert x.upload_status=="failed"
@pytest.mark.parametrize("state,ok",[("failed",1),("interrupted",1),("completed",0),("queued",0)])
def test_retry(e,state,ok):
 x,_=make(e,enqueue=False);x.upload_status=state
 if ok:assert e.s.retry(e.u,e.w,x.id)[1].id=="j1"
 else:
  with pytest.raises(ValueError):e.s.retry(e.u,e.w,x.id)
@pytest.mark.parametrize("n",range(14))
def test_identifier_payload_never_has_secret(e,n):
 x,_=make(e,enqueue=False);p=e.s._payload(x);assert all(word not in str(p).lower() for word in ("token","secret","credential"))
def test_schedule_preserves_same_upload_id(e):
 e.s.services.schedule_service=SimpleNamespace(create_once=lambda *a,**k:SimpleNamespace(id="s1"))
 x,s=e.s.schedule(e.u,e.w,e.a,e.v,"caption","2035-01-01 09:00","UTC",e.p)
 assert x.schedule_id==s.id and x.upload_status=="pending" and e.s._payload(x)["instagram_upload_id"]==x.id
