import io
import json

from app.application.muapi_tiktok import MuApiTikTokClient, R2TemporaryVideo


class _Response:
    def __init__(self, value): self.value = value
    def __enter__(self): return self
    def __exit__(self, *_args): return None
    def read(self): return json.dumps(self.value).encode()


def test_private_publish_uses_self_only_and_current_muapi_fields():
    seen = {}
    def opener(request, timeout):
        seen["payload"] = json.loads(request.data)
        return _Response({"request_id": "request-1"})
    client = MuApiTikTokClient("secret", opener=opener)
    assert client.publish_private(account_id=1014, media_url="https://signed.example/video", title="pilot") == "request-1"
    assert seen["payload"]["privacy_level"] == "SELF_ONLY"
    assert seen["payload"]["allow_comment"] is False
    assert seen["payload"]["allow_duet"] is False
    assert seen["payload"]["allow_stitch"] is False


def test_wait_reuses_request_id_without_duplicate_publish():
    responses = iter([
        {"status": "processing"},
        {"status": "completed", "output": {"publish_id": "post-1"}},
    ])
    client = MuApiTikTokClient("secret", opener=lambda *_args, **_kwargs: _Response(next(responses)))
    result = client.wait("request-1", timeout_seconds=30, interval_seconds=0, sleeper=lambda _n: None)
    assert result.publish_id == "post-1"


def test_r2_delivery_uses_private_presigned_url_and_deletes(tmp_path):
    video = tmp_path / "pilot.mp4"; video.write_bytes(b"video")
    class S3:
        def __init__(self): self.deleted = None
        def upload_file(self, path, bucket, key, ExtraArgs): self.uploaded = (path, bucket, key, ExtraArgs)
        def generate_presigned_url(self, *_args, **_kwargs): return "https://signed.example/video"
        def delete_object(self, **kwargs): self.deleted = kwargs
    s3 = S3()
    delivery = R2TemporaryVideo(endpoint_url="https://r2", access_key_id="a", secret_access_key="s", client=s3)
    key, url = delivery.upload(video)
    assert url == "https://signed.example/video"
    assert s3.uploaded[3] == {"ContentType": "video/mp4"}
    delivery.delete(key)
    assert s3.deleted == {"Bucket": "social-publishing-temp", "Key": key}
