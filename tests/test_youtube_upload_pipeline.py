"""Mocked Phase 5A.2 coverage: no network, OAuth, live database, or live media."""
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from app.services.youtube_uploads import YouTubeUploadService
from app.queueing.dispatcher import default_registry
from app.cli import build_parser

class Repo:
    def __init__(self): self.items={}; self.created=[]
    def create(self, **data):
        item=SimpleNamespace(id=f"upload-{len(self.created)}", attempt_count=0, upload_progress=0, youtube_video_id=None, youtube_video_url=None, safe_error_message=None, **data)
        self.items[item.id]=item; self.created.append(item); return item
    def get(self, workspace_id, item_id):
        item=self.items.get(item_id); return item if item and item.workspace_id==workspace_id else None
    def get_any(self, item_id): return self.items.get(item_id)
    def save(self, item): self.items[item.id]=item
    def cancel(self, workspace_id, item_id):
        item=self.get(workspace_id,item_id)
        if not item: raise ValueError("Upload not found")
        if item.upload_status=="completed": raise ValueError("Completed uploads cannot be cancelled")
        item.upload_status="cancelled"; return item

class Queue:
    def __init__(self): self.payloads=[]
    def enqueue(self, user, workspace, job_type, payload, project=None):
        self.payloads.append((job_type,payload)); return SimpleNamespace(id="job-1")

@pytest.fixture
def env(tmp_path):
    repo=Repo(); queue=Queue()
    user=SimpleNamespace(id="user",is_active=True,is_superuser=True)
    workspace=SimpleNamespace(id="workspace")
    account=SimpleNamespace(id="account",platform="youtube",status="connected",channel_id="UCtest",workspace_id="workspace")
    services=SimpleNamespace(workspaces=SimpleNamespace(), queue=queue, settings=SimpleNamespace(supported_video_extensions=[".mp4", ".mov"],youtube_default_category_id="22",youtube_upload_max_attempts=3,youtube_upload_chunk_size=1024,youtube_upload_progress_step=10,youtube_oauth_scopes=[]), accounts=SimpleNamespace(get=lambda workspace_id, account_id: account if (workspace_id, account_id)==(workspace.id, account.id) else None), credential_store=SimpleNamespace(load=lambda _: {}))
    service=YouTubeUploadService(repo,services)
    video=tmp_path/"video.mp4"; video.write_bytes(b"video")
    return service,repo,queue,user,workspace,account,video,tmp_path

def test_valid_mp4_queues_private_upload(env):
    service,repo,queue,user,ws,account,video,_=env
    upload,job=service.queue(user,ws,account,video,"  Test  ","  desc  ",[" tag ","", "tag", "two"])
    assert upload.privacy_status=="private" and upload.title=="Test" and json.loads(upload.tags_json)==["tag","two"]

def test_queue_persists_explicit_youtube_audience_setting(env):
    service,repo,queue,user,ws,account,video,_=env
    upload,_=service.queue(user,ws,account,video,"Test",made_for_kids=True)
    assert upload.made_for_kids is True
    with pytest.raises(ValueError,match="boolean"):
        service.queue(user,ws,account,video,"Test",made_for_kids="false")


@pytest.mark.parametrize("filename,content,error",[("missing.mp4",None,"not found"),("zero.mp4",b"","invalid"),("bad.txt",b"x","invalid")])
def test_video_file_validation(env,filename,content,error):
    service,_,_,user,ws,account,_,root=env; path=root/filename
    if content is not None:path.write_bytes(content)
    with pytest.raises(ValueError,match=error):service.queue(user,ws,account,path,"Title")

@pytest.mark.parametrize("title",["","   ","x"*101])
def test_title_validation(env,title):
    service,_,_,user,ws,account,video,_=env
    with pytest.raises(ValueError):service.queue(user,ws,account,video,title)

@pytest.mark.parametrize("privacy",["publicish","friends",""])
def test_privacy_validation(env,privacy):
    service,_,_,user,ws,account,video,_=env
    with pytest.raises(ValueError):service.queue(user,ws,account,video,"Title",privacy=privacy)

@pytest.mark.parametrize("suffix,size",[(".jpg",10),(".png",10),(".gif",10),(".jpg",2*1024*1024+1)])
def test_thumbnail_validation(env,suffix,size):
    service,_,_,user,ws,account,video,root=env; thumb=root/f"thumb{suffix}"; thumb.write_bytes(b"x"*size)
    if suffix in {".jpg",".png"} and size<=2*1024*1024:service.queue(user,ws,account,video,"Title",thumbnail=thumb)
    else:
        with pytest.raises(ValueError):service.queue(user,ws,account,video,"Title",thumbnail=thumb)

@pytest.mark.parametrize("status,platform",[("disconnected","youtube"),("connected","facebook")])
def test_account_validation(env,status,platform):
    service,_,_,user,ws,account,video,_=env; account.status=status;account.platform=platform
    with pytest.raises(ValueError):service.queue(user,ws,account,video,"Title")

def test_queue_payload_identifiers_only(env):
    service,_,queue,user,ws,account,video,_=env; upload,_=service.queue(user,ws,account,video,"Title")
    job_type,payload=queue.payloads[0]
    assert job_type=="youtube_upload_video" and set(payload)=={"workspace_id","social_account_id","youtube_upload_id"}
    assert not any("token" in str(value).lower() or "secret" in str(value).lower() for value in payload.values())

def test_upload_handler_registered(): assert "youtube_upload_video" in default_registry().names()

@pytest.mark.parametrize("argv",[
 ["youtube","upload","--workspace","w","--account","a","--file","x.mp4","--title","T","--made-for-kids"],
 ["youtube","upload-status","--workspace","w","id"], ["youtube","upload-list","--workspace","w"],
 ["youtube","upload-retry","--workspace","w","id"], ["youtube","upload-cancel","--workspace","w","id"],
])
def test_upload_cli_parsers(argv): assert build_parser().parse_args(argv).command=="youtube"

@pytest.mark.parametrize("state,allowed",[("failed",True),("interrupted",True),("completed",False),("queued",False)])
def test_retry_state_rules(env,state,allowed):
    service,repo,queue,user,ws,account,video,_=env; upload,_=service.queue(user,ws,account,video,"Title");upload.upload_status=state
    if allowed:assert service.retry(user,ws,upload.id)[0].upload_status=="queued"
    else:
        with pytest.raises(ValueError):service.retry(user,ws,upload.id)

def test_queued_upload_cancels(env):
    service,repo,_,user,ws,account,video,_=env; upload,_=service.queue(user,ws,account,video,"Title")
    assert repo.cancel(ws.id,upload.id).upload_status=="cancelled"

def test_completed_upload_cannot_cancel(env):
    service,repo,_,user,ws,account,video,_=env; upload,_=service.queue(user,ws,account,video,"Title");upload.upload_status="completed"
    with pytest.raises(ValueError):repo.cancel(ws.id,upload.id)

@pytest.mark.parametrize("tags,expected",[
 ([],[]), (["one"],["one"]), ([" one "],["one"]), (["one","one"],["one"]),
 (["one","two"],["one","two"]), (["","one"],["one"]), ([" ","two"],["two"]),
 (["a","","b"],["a","b"]), (["a"," a ","b"],["a","b"]), (["x","y","x"],["x","y"]),
 (["tag one"],["tag one"]), (["first","second","third"],["first","second","third"]),
 (["  first","second  "],["first","second"]), (["one"," ","one","two"],["one","two"]),
])
def test_tag_normalization(env,tags,expected):
    service,_,_,user,ws,account,video,_=env
    upload,_=service.queue(user,ws,account,video,"Title",tags=tags)
    assert json.loads(upload.tags_json)==expected
