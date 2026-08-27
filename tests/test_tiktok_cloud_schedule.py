import io
import json
from datetime import datetime, timedelta, timezone

from app.application.tiktok_cloud_schedule import TikTokCloudScheduler


class S3:
    def upload_file(self, *args, **kwargs): self.uploaded = (args, kwargs)
    def delete_object(self, **kwargs): self.deleted = kwargs


class Response:
    def __init__(self, value): self.value = value
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def read(self): return json.dumps(self.value).encode()


def test_schedule_uploads_private_object_and_submits_future_utc_job(tmp_path):
    video = tmp_path / "v.mp4"; video.write_bytes(b"video")
    seen = {}
    def opener(request, timeout):
        seen["body"] = json.loads(request.data); seen["authorization"] = request.headers["Authorization"]
        return Response({"id": "job-1", "status": "queued", "scheduled_at": seen["body"]["scheduled_at"]})
    s3 = S3()
    client = TikTokCloudScheduler(worker_url="https://scheduler.example", desktop_token="token",
        r2_endpoint="https://r2", r2_access_key="a", r2_secret_key="s", s3_client=s3, opener=opener)
    result = client.schedule(video_path=video, account_id=1014, title="caption",
        scheduled_at=datetime.now(timezone.utc) + timedelta(hours=1))
    assert result.job_id == "job-1"
    assert seen["authorization"] == "Bearer token"
    assert seen["body"]["account_id"] == 1014
    assert s3.uploaded[1]["ExtraArgs"] == {"ContentType": "video/mp4"}


def test_status_uses_authenticated_worker_endpoint():
    seen = {}
    def opener(request, timeout):
        seen["url"] = request.full_url
        seen["authorization"] = request.headers["Authorization"]
        return Response({"id": "job-1", "status": "completed", "scheduled_at": "future", "publish_id": "post-1"})
    client = TikTokCloudScheduler(worker_url="https://scheduler.example", desktop_token="token",
        r2_endpoint="https://r2", r2_access_key="a", r2_secret_key="s", s3_client=S3(), opener=opener)
    result = client.status("job-1")
    assert result.status == "completed" and result.publish_id == "post-1"
    assert seen == {"url": "https://scheduler.example/v1/jobs/job-1", "authorization": "Bearer token"}
