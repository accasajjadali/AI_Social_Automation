from types import SimpleNamespace
from app.queueing.dispatcher import default_registry
from app.workers.handlers.tiktok_upload_video import tiktok_upload_video

def test_tiktok_worker_registration():
 assert default_registry().get("tiktok_upload_video") is tiktok_upload_video

def test_tiktok_worker_mocked_success(tmp_path):
 video=tmp_path/"video.mp4";video.write_bytes(b"video")
 upload=SimpleNamespace(id="upload",workspace_id="workspace",connected_account_id="account",local_file_path=str(video),status="queued",attempts=0,progress=0,tiktok_publish_id=None,tiktok_video_id=None,tiktok_share_url=None,safe_error=None,completed_at=None)
 saved=[]
 repository=SimpleNamespace(get=lambda w,id:upload if (w,id)==("workspace","upload") else None,save=lambda item:saved.append(item))
 account=SimpleNamespace(id="account",platform="tiktok",status="connected",is_active=True)
 class Boundary:
  def initialise(self,c,u):return {}
  def transfer(self,c,u,s):return {}
  def publish(self,c,u,t):return {"publish_id":"publish"}
  def poll(self,c,p):return {"status":"completed","video_id":"video","share_url":"url"}
 services=SimpleNamespace(tiktok_uploads=repository,accounts=SimpleNamespace(get=lambda w,a:account),credential_store=SimpleNamespace(load=lambda a:{"token":"secret"}),tiktok_boundary=Boundary())
 result=tiktok_upload_video(SimpleNamespace(services=services),SimpleNamespace(workspace_id="workspace"),{"workspace_id":"workspace","social_account_id":"account","tiktok_upload_id":"upload"})
 assert result["status"]=="completed" and upload.attempts==1 and upload.tiktok_publish_id=="publish" and upload.tiktok_video_id=="video" and upload.tiktok_share_url=="url"

def test_tiktok_worker_completed_is_idempotent():
 upload=SimpleNamespace(id="upload",workspace_id="workspace",status="completed",tiktok_publish_id="publish")
 services=SimpleNamespace(tiktok_uploads=SimpleNamespace(get=lambda *_:upload))
 result=tiktok_upload_video(SimpleNamespace(services=services),SimpleNamespace(workspace_id="workspace"),{"workspace_id":"workspace","social_account_id":"account","tiktok_upload_id":"upload"})
 assert result["publish_id"]=="publish"
