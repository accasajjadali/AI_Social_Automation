from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import json

from app.application.folder_routing import MappingFileState
from app.application.folder_tiktok_cloud import FolderTikTokCloudService, CONFIG_TARGET


class Credentials:
    def read(self, target):
        assert target == CONFIG_TARGET
        return json.dumps({"worker_url":"https://worker.example","desktop_token":"token","r2_endpoint":"https://r2","r2_access_key":"a","r2_secret_key":"s","account_ids":{"trend.pulse97":1014}}).encode()


class Routing:
    def __init__(self, path):
        self.mapping = SimpleNamespace(id="m", platform=SimpleNamespace(value="tiktok"), destination_identity="trend.pulse97", enabled=True, configuration={"tiktok_cloud":{"enabled":True,"jobs":{}}})
        self.source = SimpleNamespace(id="s", state=MappingFileState.DISCOVERED, source_path=str(path))
    def get_mapping(self, _w, _m): return self.mapping
    def list_source_files(self, _w, _m): return (self.source,)
    def update_mapping_configuration(self, _w, _m, value): self.mapping.configuration=value; return self.mapping
    def transition_source_file(self, _w, _s, state, **kwargs): self.source.state=state; return self.source


def test_folder_tiktok_uses_generated_title_hashtags_and_assigned_slot(tmp_path, monkeypatch):
    video=tmp_path/"render.mp4";video.write_bytes(b"video")
    routing=Routing(video)
    review=SimpleNamespace(approved=True,draft=SimpleNamespace(title="Monster reveal",hashtags=("#Ocean","#Monster")))
    scheduled=datetime.now(timezone.utc)+timedelta(hours=1)
    seen={}
    class Client:
        def schedule(self,**kwargs): seen.update(kwargs); return SimpleNamespace(job_id="job-1",status="queued",scheduled_at=scheduled.isoformat())
    service=FolderTikTokCloudService(workspace_id="w",routing=routing,reviews=SimpleNamespace(get=lambda *_:review),renderer=SimpleNamespace(current_completed=lambda *_:SimpleNamespace(output_path=str(video))),render_scheduler=SimpleNamespace(status=lambda *_:SimpleNamespace(due_at=scheduled)),credential_backend=Credentials())
    monkeypatch.setattr(service,"_client",lambda _configuration:Client())
    events=service.tick("m")
    assert seen["title"] == "Monster reveal #Ocean #Monster"
    assert seen["account_id"] == 1014 and seen["scheduled_at"] == scheduled
    assert routing.source.state is MappingFileState.SCHEDULED
    assert events[-1].state == "scheduled"



def test_cancelled_job_restages_vertical_render_in_original_slot(tmp_path, monkeypatch):
    video = tmp_path / "vertical.mp4"
    video.write_bytes(b"vertical-video")
    routing = Routing(video)
    scheduled = datetime.now(timezone.utc) + timedelta(days=1)
    routing.source.state = MappingFileState.SCHEDULED
    routing.mapping.configuration["tiktok_cloud"]["jobs"] = {
        "s": {
            "job_id": "cancelled-square-job",
            "status": "queued",
            "scheduled_at": scheduled.isoformat(),
        }
    }
    review = SimpleNamespace(
        approved=True,
        draft=SimpleNamespace(
            title="Vertical monster reveal",
            hashtags=("#Ocean", "#Vertical"),
        ),
    )
    seen = {}

    class Client:
        def status(self, job_id):
            assert job_id == "cancelled-square-job"
            return SimpleNamespace(status="cancelled")

        def schedule(self, **kwargs):
            seen.update(kwargs)
            return SimpleNamespace(
                job_id="replacement-vertical-job",
                status="queued",
                scheduled_at=scheduled.isoformat(),
            )

    service = FolderTikTokCloudService(
        workspace_id="w",
        routing=routing,
        reviews=SimpleNamespace(get=lambda *_: review),
        renderer=SimpleNamespace(
            current_completed=lambda *_: SimpleNamespace(output_path=str(video))
        ),
        render_scheduler=SimpleNamespace(status=lambda *_: None),
        credential_backend=Credentials(),
    )
    monkeypatch.setattr(service, "_client", lambda _configuration: Client())

    events = service.tick("m")

    job = routing.mapping.configuration["tiktok_cloud"]["jobs"]["s"]
    assert job["job_id"] == "replacement-vertical-job", {
        "events": events,
        "seen": seen,
        "stored_job": job,
    }
    assert seen["scheduled_at"] == scheduled
    assert seen["video_path"] == str(video)
    assert events[-1].state == "scheduled"
    assert "original TikTok slot" in events[-1].message
