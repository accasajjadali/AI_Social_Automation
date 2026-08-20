from app.database.session import create_database, create_session_factory
from app.repositories.tiktok_uploads import TikTokUploadRepository
from app.services.tiktok_uploads import TikTokUploadService
from app.queueing.models import TikTokUploadPayload
from app.cli import build_parser
from types import SimpleNamespace
import pytest


def test_tiktok_upload_persistence(tmp_path):
    database_url=f"sqlite:///{tmp_path / 'tiktok.sqlite3'}"
    create_database(database_url)
    repository=TikTokUploadRepository(create_session_factory(database_url))
    upload=repository.create(workspace_id="workspace-a",project_id="project-a",connected_account_id="account-a",local_file_path="video.mp4",caption="Caption",privacy_level="private",allow_comments=False,allow_duet=False,allow_stitch=False,user_confirmed=True,music_usage_confirmed=True)
    stored=repository.get("workspace-a",upload.id)
    assert stored.id==upload.id and stored.user_confirmed and stored.music_usage_confirmed
    assert repository.get("workspace-b",upload.id) is None
    assert [item.id for item in repository.list("workspace-a")]==[upload.id]
    assert repository.update_progress("workspace-a",upload.id,50).progress==50
    assert repository.complete("workspace-a",upload.id,"publish-1","video-1","https://example.invalid/video-1").tiktok_video_id=="video-1"
    assert repository.fail("workspace-a",upload.id,"safe failure").safe_error=="safe failure"


@pytest.fixture
def tiktok_service(tmp_path):
    class Repository:
        def __init__(self):self.items=[]
        def create(self,**data):self.items.append(SimpleNamespace(id=f"upload-{len(self.items)+1}",**data));return self.items[-1]
    repository=Repository();video=tmp_path/"video.mp4";video.write_bytes(b"video")
    services=SimpleNamespace(workspaces=SimpleNamespace(),settings=SimpleNamespace(supported_video_extensions=[".mp4"]))
    return TikTokUploadService(repository,services),repository,SimpleNamespace(id="u",is_active=True,is_superuser=True),SimpleNamespace(id="w"),SimpleNamespace(id="a",workspace_id="w",platform="tiktok",status="connected",is_active=True),video

def test_tiktok_service_creates_trimmed_local_record(tiktok_service):
    service,repository,user,workspace,account,video=tiktok_service
    item=service.create(user,workspace,account,video,"  hello   world  ",allow_comments="true",allow_duet=1,user_confirmed=True,music_usage_confirmed=True)
    assert item.caption=="hello   world" and item.privacy_level=="private" and item.allow_comments and item.allow_duet and len(repository.items)==1

@pytest.mark.parametrize("platform,status,workspace_id",[("youtube","connected","w"),("tiktok","disconnected","w"),("tiktok","connected","other")])
def test_tiktok_service_rejects_invalid_account(tiktok_service,platform,status,workspace_id):
    service,repository,user,workspace,account,video=tiktok_service;account.platform=platform;account.status=status;account.workspace_id=workspace_id
    with pytest.raises(ValueError):service.create(user,workspace,account,video,"caption",user_confirmed=True,music_usage_confirmed=True)

@pytest.mark.parametrize("value",["yes",{},2])
def test_tiktok_service_rejects_ambiguous_boolean(tiktok_service,value):
    service,repository,user,workspace,account,video=tiktok_service
    with pytest.raises(ValueError):service.create(user,workspace,account,video,"caption",allow_comments=value,user_confirmed=True,music_usage_confirmed=True)

def test_tiktok_service_requires_both_explicit_confirmations(tiktok_service):
    service,repository,user,workspace,account,video=tiktok_service
    with pytest.raises(ValueError,match="confirmation"):
        service.create(user,workspace,account,video,"caption")
    with pytest.raises(ValueError,match="confirmation"):
        service.create(user,workspace,account,video,"caption",user_confirmed=True)
    assert repository.items==[]


def test_tiktok_queue_payload_is_identifier_only():
    payload=TikTokUploadPayload(workspace_id="workspace",social_account_id="account",tiktok_upload_id="upload").model_dump()
    assert set(payload)=={"workspace_id","social_account_id","tiktok_upload_id"}
    assert not {"access_token","refresh_token","client_secret","encrypted_credential","caption","local_file_path"}.intersection(payload)

def test_tiktok_schedule_payload_uses_same_upload_id(tiktok_service,monkeypatch):
    service,repository,user,workspace,account,video=tiktok_service
    repository.save=lambda item:None
    service.services.schedule_service=SimpleNamespace(create_once=lambda *args:SimpleNamespace(id="schedule-1",job_payload=""))
    upload,schedule=service.schedule(user,workspace,account,video,"caption","2035-01-01 09:00","UTC",SimpleNamespace(id="project",workspace_id="w"),user_confirmed=True,music_usage_confirmed=True)
    assert upload.schedule_id==schedule.id and upload.status=="pending"

def test_tiktok_retry_uses_identifier_only_payload(tiktok_service):
    service,repository,user,workspace,account,video=tiktok_service
    upload=service.create(user,workspace,account,video,"caption",user_confirmed=True,music_usage_confirmed=True);upload.id="upload";upload.status="failed";repository.get=lambda w,id:upload;repository.save=lambda x:None
    service.services.accounts=SimpleNamespace(get=lambda w,a:account);calls=[];service.services.queue=SimpleNamespace(enqueue=lambda *args:(calls.append(args) or SimpleNamespace(id="job")))
    result,job=service.retry(user,workspace,"upload")
    assert result.id=="upload" and set(calls[0][3])=={"workspace_id","social_account_id","tiktok_upload_id"}

def test_tiktok_direct_cancel_is_local_and_idempotent(tiktok_service):
    service,repository,user,workspace,account,video=tiktok_service
    upload=service.create(user,workspace,account,video,"caption",user_confirmed=True,music_usage_confirmed=True);upload.id="upload";upload.status="queued";upload.tiktok_publish_id="existing";repository.get=lambda w,id:upload;repository.save=lambda x:None
    service.services.accounts=SimpleNamespace(get=lambda w,a:account);service.services.jobs=SimpleNamespace(list=lambda *a,**k:[]);service.services.queue=SimpleNamespace(cancel=lambda *a:None)
    assert service.cancel(user,workspace,"upload").status=="cancelled" and service.cancel(user,workspace,"upload").tiktok_publish_id=="existing"

def test_tiktok_cli_parsers():
    assert build_parser().parse_args(["tiktok","upload","--workspace","w","--account","a","--file","v.mp4"]).privacy=="private"
