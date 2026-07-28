"""Mocked thumbnail and playlist behaviour; no OAuth credentials or network."""
import json
from types import SimpleNamespace
import pytest

from app.cli import build_parser
from app.services.youtube_uploads import YouTubeUploadService


class Repo:
 def __init__(self):self.items={}
 def create(self,**data):
  item=SimpleNamespace(id=f"u{len(self.items)+1}",schedule_id=None,job_id=None,attempt_count=0,upload_progress=0,**data);self.items[item.id]=item;return item
 def get(self,w,id):return self.items.get(id)
 def get_any(self,id):return self.items.get(id)
 def save(self,item):self.items[item.id]=item

class Queue:
 def __init__(self):self.calls=[]
 def enqueue(self,*args):self.calls.append(args);return SimpleNamespace(id=f"j{len(self.calls)}")

@pytest.fixture
def env(tmp_path):
 repo=Repo();queue=Queue();user=SimpleNamespace(id="user",is_active=True,is_superuser=True);ws=SimpleNamespace(id="ws");project=SimpleNamespace(id="project",workspace_id="ws");account=SimpleNamespace(id="account",workspace_id="ws",platform="youtube",status="connected",channel_id="UCmock")
 services=SimpleNamespace(workspaces=SimpleNamespace(),queue=queue,settings=SimpleNamespace(supported_video_extensions=[".mp4"],youtube_default_category_id="22",youtube_upload_max_attempts=3,youtube_upload_chunk_size=1024,youtube_upload_progress_step=10),accounts=SimpleNamespace(get=lambda *_:account),credential_store=SimpleNamespace())
 video=tmp_path/"video.mp4";video.write_bytes(b"video");thumbnail=tmp_path/"thumb.png";thumbnail.write_bytes(b"image")
 return SimpleNamespace(service=YouTubeUploadService(repo,services),repo=repo,queue=queue,user=user,ws=ws,project=project,account=account,video=video,thumbnail=thumbnail)

def create(env,playlists=None,thumbnail=True):
 return env.service.queue(env.user,env.ws,env.account,env.video,"Title",thumbnail=env.thumbnail if thumbnail else None,project=env.project,enqueue=False,playlists=playlists)[0]

@pytest.mark.parametrize("name",["missing.png","folder"])
def test_thumbnail_missing_or_directory_is_rejected(env,name):
 path=env.thumbnail.with_name(name)
 if name=="folder":path.mkdir()
 with pytest.raises(ValueError,match="thumbnail is invalid"):create(env,thumbnail=False) if False else env.service.queue(env.user,env.ws,env.account,env.video,"T",thumbnail=path)

@pytest.mark.parametrize("suffix",[".txt",".svg"])
def test_thumbnail_extension_is_rejected(env,suffix):
 bad=env.thumbnail.with_suffix(suffix);bad.write_bytes(b"x")
 with pytest.raises(ValueError):env.service.queue(env.user,env.ws,env.account,env.video,"T",thumbnail=bad)

@pytest.mark.parametrize("suffix",[".jpg",".jpeg",".png"])
def test_common_thumbnail_extensions_are_accepted(env,suffix):
 image=env.thumbnail.with_suffix(suffix);image.write_bytes(b"x")
 assert env.service.queue(env.user,env.ws,env.account,env.video,"T",thumbnail=f"  {image}  ",enqueue=False)[0].thumbnail_status=="pending"

@pytest.mark.parametrize("values,expected",[(None,[]),([],[]),(["one"],["one"]),([" one ","","two","one","  three "],["one","two","three"])])
def test_playlist_normalization_preserves_order(env,values,expected):
 upload=create(env,values)
 assert json.loads(upload.playlist_ids_json)==expected

def test_queue_payloads_are_identifier_only(env):
 upload=create(env,["p1"])
 for kind in ("thumbnail","playlists"):
  if kind=="thumbnail":upload.youtube_video_id="v";upload.thumbnail_status="failed"
  else:upload.playlist_results_json=json.dumps({"p1":{"status":"failed"}});upload.youtube_video_id="v"
  _,job=(env.service.retry_thumbnail if kind=="thumbnail" else env.service.retry_playlists)(env.user,env.ws,upload.id)
  payload=env.queue.calls[-1][3]
  assert set(payload)=={"workspace_id","social_account_id","youtube_upload_id"} and not any(word in json.dumps(payload).lower() for word in ("token","secret","credential"))

def test_thumbnail_success_and_idempotency(env,monkeypatch):
 upload=create(env);upload.youtube_video_id="video";calls=[]
 class Thumbnails:
  def set(self,**kwargs):calls.append(kwargs);return SimpleNamespace(execute=lambda:{})
 client=SimpleNamespace(thumbnails=lambda:Thumbnails())
 monkeypatch.setattr(env.service,"_client",lambda _:client);monkeypatch.setattr("googleapiclient.http.MediaFileUpload",lambda *a,**k:object())
 env.service.perform_thumbnail(upload.id);env.service.perform_thumbnail(upload.id)
 assert upload.thumbnail_status=="completed" and len(calls)==1

def test_thumbnail_failure_preserves_completed_video(env,monkeypatch):
 upload=create(env);upload.youtube_video_id="video";upload.upload_status="completed"
 client=SimpleNamespace(thumbnails=lambda:SimpleNamespace(set=lambda **_:SimpleNamespace(execute=lambda:(_ for _ in ()).throw(RuntimeError("secret token")))))
 monkeypatch.setattr(env.service,"_client",lambda _:client);monkeypatch.setattr("googleapiclient.http.MediaFileUpload",lambda *a,**k:object())
 env.service.perform_thumbnail(upload.id)
 assert upload.upload_status=="completed" and upload.youtube_video_id=="video" and upload.thumbnail_status=="failed" and "secret" not in upload.thumbnail_warning.lower()

def test_playlist_partial_success_is_persisted_and_retry_is_idempotent(env,monkeypatch):
 upload=create(env,["one","two"]);upload.youtube_video_id="video";upload.upload_status="completed";calls=[]
 class Items:
  def insert(self,**kwargs):
   playlist=kwargs["body"]["snippet"]["playlistId"];calls.append(playlist)
   return SimpleNamespace(execute=lambda: {} if playlist=="one" else (_ for _ in ()).throw(RuntimeError("nope")))
 client=SimpleNamespace(playlistItems=lambda:Items())
 monkeypatch.setattr(env.service,"_client",lambda _:client)
 env.service.perform_playlists(upload.id);results=json.loads(upload.playlist_results_json)
 assert results["one"]["status"]=="completed" and results["two"]["status"]=="failed"
 _,job=env.service.retry_playlists(env.user,env.ws,upload.id);assert job.id=="j1"
 env.service.perform_playlists(upload.id)
 assert calls.count("one")==1 and calls.count("two")==2 and upload.upload_status=="completed"

def test_completed_thumbnail_cannot_be_retried(env):
 upload=create(env);upload.youtube_video_id="video";upload.thumbnail_status="completed"
 with pytest.raises(ValueError,match="already completed"):env.service.retry_thumbnail(env.user,env.ws,upload.id)

def test_scheduling_retains_post_upload_configuration(env):
 upload=create(env,["p1","p2"])
 assert upload.local_thumbnail_path.endswith("thumb.png") and json.loads(upload.playlist_ids_json)==["p1","p2"]

def test_blank_thumbnail_is_treated_as_not_requested(env):
 upload=env.service.queue(env.user,env.ws,env.account,env.video,"Title",thumbnail="   ",enqueue=False)[0]
 assert upload.local_thumbnail_path is None and upload.thumbnail_status=="not_requested"

def test_zero_playlists_need_no_post_upload_work(env,monkeypatch):
 upload=create(env,[]);upload.youtube_video_id="video";called=[]
 monkeypatch.setattr(env.service,"_client",lambda _:called.append(True))
 env.service.perform_playlists(upload.id)
 assert called==[] and json.loads(upload.playlist_results_json)=={}

def test_post_upload_handlers_are_registered():
 from app.queueing.dispatcher import default_registry
 assert {"youtube_upload_thumbnail","youtube_upload_playlists"}.issubset(default_registry().names())

def test_thumbnail_retry_requires_completed_video(env):
 upload=create(env);upload.thumbnail_status="failed"
 with pytest.raises(ValueError,match="Completed YouTube upload"):
  env.service.retry_thumbnail(env.user,env.ws,upload.id)

def test_playlist_retry_requires_a_failed_entry(env):
 upload=create(env,["p1"]);upload.youtube_video_id="video"
 with pytest.raises(ValueError,match="No failed playlist"):
  env.service.retry_playlists(env.user,env.ws,upload.id)

def test_playlist_failure_warning_is_safe(env,monkeypatch):
 upload=create(env,["p1"]);upload.youtube_video_id="video";upload.upload_status="completed"
 client=SimpleNamespace(playlistItems=lambda:SimpleNamespace(insert=lambda **_:SimpleNamespace(execute=lambda:(_ for _ in ()).throw(RuntimeError("access_token=bad")))))
 monkeypatch.setattr(env.service,"_client",lambda _:client)
 env.service.perform_playlists(upload.id)
 assert "access_token" not in upload.safe_error_message and json.loads(upload.playlist_results_json)["p1"]["status"]=="failed"

@pytest.mark.parametrize("argv",[
 ["youtube","upload","--workspace","w","--account","a","--file","v.mp4","--title","T","--thumbnail","t.png","--playlist","one","--playlist","two"],
 ["youtube","schedule","--workspace","w","--project","p","--account","a","--file","v.mp4","--title","T","--publish-at","2035-01-01 09:00","--timezone","UTC","--thumbnail","t.png","--playlist","one"],
 ["youtube","thumbnail-retry","--workspace","w","id"], ["youtube","playlist-retry","--workspace","w","id"]])
def test_post_upload_cli_parsers(argv):
 args=build_parser().parse_args(argv);assert args.command=="youtube"
