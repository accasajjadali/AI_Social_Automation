import urllib.parse

import pytest

from app.platforms.http_json import HttpResult
from app.platforms.meta import MetaGraphApiTransport, MetaGraphTransportError


class FakeHttp:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, *, headers=None, body=None):
        self.calls.append((method, url, headers or {}, body))
        return HttpResult(200, self.responses.pop(0))


def test_facebook_page_video_uses_exact_page_and_local_file(tmp_path):
    video = tmp_path / "safe.mp4"
    video.write_bytes(b"video")
    http = FakeHttp([{"id": "video-1", "permalink_url": "https://facebook.test/video-1"}])

    result = MetaGraphApiTransport(http).publish_facebook_page_video("page-7", video, "Title", "Caption", "secret-token")

    method, url, headers, body = http.calls[0]
    assert method == "POST" and url.endswith("/page-7/videos")
    assert headers["Content-Type"].startswith("multipart/form-data; boundary=")
    assert b"Title" in body and b"Caption" in body and b"video" in body
    assert "secret-token" not in repr(result)
    assert result["id"] == "video-1"


def test_instagram_reel_runs_resumable_create_upload_poll_publish(tmp_path):
    video = tmp_path / "safe.mp4"
    video.write_bytes(b"video")
    http = FakeHttp([
        {"id": "container-1", "uri": "https://rupload.test/session"},
        {"success": True},
        {"status_code": "IN_PROGRESS"},
        {"status_code": "FINISHED"},
        {"id": "media-1"},
        {"permalink": "https://instagram.test/reel/media-1"},
    ])
    transport = MetaGraphApiTransport(http, poll_attempts=3, poll_interval_seconds=0, sleeper=lambda _: None)

    result = transport.publish_instagram_reel("ig-9", video, "Caption", "secret-token")

    assert [call[0] for call in http.calls] == ["POST", "POST", "GET", "GET", "POST", "GET"]
    assert http.calls[0][1].endswith("/ig-9/media")
    assert urllib.parse.parse_qs(http.calls[0][3].decode())["upload_type"] == ["resumable"]
    assert http.calls[1][1] == "https://rupload.test/session"
    assert http.calls[1][2]["offset"] == "0" and http.calls[1][2]["file_size"] == "5"
    assert http.calls[4][1].endswith("/ig-9/media_publish")
    assert result == {"id": "media-1", "permalink": "https://instagram.test/reel/media-1"}


def test_instagram_processing_error_is_safe(tmp_path):
    video = tmp_path / "safe.mp4"
    video.write_bytes(b"video")
    http = FakeHttp([{"id": "container-1", "uri": "https://rupload.test/session"}, {}, {"status_code": "ERROR", "status": "access_token=leak"}])

    with pytest.raises(MetaGraphTransportError, match="processing failed") as caught:
        MetaGraphApiTransport(http).publish_instagram_reel("ig-9", video, "Caption", "secret-token")
    assert "secret-token" not in str(caught.value)
