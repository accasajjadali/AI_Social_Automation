import json
from types import SimpleNamespace

import pytest

from app.platforms.http_json import HttpResult
from app.platforms.tiktok import TikTokPublishingBoundary, TikTokTransportError, TikTokUploadRequest


class FakeHttp:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, *, headers=None, body=None):
        self.calls.append((method, url, headers or {}, body))
        return HttpResult(200, self.responses.pop(0) if self.responses else {})


def request(video, **changes):
    values = dict(media_path=video, title="A careful #art transformation", privacy_level="SELF_ONLY", allow_comments=False, allow_duet=False, allow_stitch=False, user_confirmed=True, music_usage_confirmed=True, audited_client=False)
    values.update(changes)
    return TikTokUploadRequest(**values)


def creator():
    return {"creator_nickname": "Creator", "privacy_level_options": ["SELF_ONLY", "PUBLIC_TO_EVERYONE"], "max_video_post_duration_sec": 180}


def test_tiktok_direct_post_queries_creator_uploads_and_polls(tmp_path):
    video = tmp_path / "safe.mp4"
    video.write_bytes(b"abcdefgh")
    ok = {"error": {"code": "ok"}}
    http = FakeHttp([
        {**ok, "data": creator()},
        {**ok, "data": {"publish_id": "publish-1", "upload_url": "https://upload.test/one"}},
        {}, {},
        {**ok, "data": {"status": "PROCESSING_UPLOAD"}},
        {**ok, "data": {"status": "PUBLISH_COMPLETE", "publicaly_available_post_id": ["video-1"]}},
    ])
    transport = TikTokPublishingBoundary(http, chunk_size=4, poll_attempts=3, poll_interval_seconds=0, sleeper=lambda _: None)

    result = transport.post_video("secret-token", request(video))

    assert result["status"] == "PUBLISH_COMPLETE"
    assert http.calls[0][1].endswith("/creator_info/query/")
    initial = json.loads(http.calls[1][3])
    assert initial["source_info"] == {"source": "FILE_UPLOAD", "video_size": 8, "chunk_size": 4, "total_chunk_count": 2}
    assert initial["post_info"]["privacy_level"] == "SELF_ONLY"
    assert [call[2]["Content-Range"] for call in http.calls[2:4]] == ["bytes 0-3/8", "bytes 4-7/8"]


def test_tiktok_trailing_bytes_are_merged_into_the_final_chunk(tmp_path):
    video = tmp_path / "remainder.mp4"
    video.write_bytes(b"abcdefghij")
    ok = {"error": {"code": "ok"}}
    http = FakeHttp([
        {**ok, "data": {"publish_id": "publish-1", "upload_url": "https://upload.test/one"}},
        {}, {},
    ])
    transport = TikTokPublishingBoundary(http, chunk_size=4)

    session = transport.initialise("secret-token", request(video), creator())
    transport.transfer("secret-token", request(video), session)

    initial = json.loads(http.calls[0][3])
    assert initial["source_info"] == {
        "source": "FILE_UPLOAD",
        "video_size": 10,
        "chunk_size": 4,
        "total_chunk_count": 2,
    }
    assert [call[2]["Content-Range"] for call in http.calls[1:]] == [
        "bytes 0-3/10",
        "bytes 4-9/10",
    ]
    assert [len(call[3]) for call in http.calls[1:]] == [4, 6]


def test_tiktok_unaudited_public_post_is_blocked_before_initialisation(tmp_path):
    video = tmp_path / "safe.mp4"
    video.write_bytes(b"video")
    transport = TikTokPublishingBoundary(FakeHttp([]))

    with pytest.raises(TikTokTransportError, match="privately"):
        transport.initialise("secret-token", request(video, privacy_level="PUBLIC_TO_EVERYONE"), creator())


@pytest.mark.parametrize("change", [{"user_confirmed": False}, {"music_usage_confirmed": False}])
def test_tiktok_requires_current_explicit_confirmations(tmp_path, change):
    video = tmp_path / "safe.mp4"
    video.write_bytes(b"video")
    with pytest.raises(TikTokTransportError, match="explicit confirmation"):
        TikTokPublishingBoundary(FakeHttp([])).initialise("secret-token", request(video, **change), creator())


def test_tiktok_provider_error_never_exposes_provider_message_or_token(tmp_path):
    video = tmp_path / "safe.mp4"
    video.write_bytes(b"video")
    http = FakeHttp([{"error": {"code": "scope_not_authorized", "message": "secret-token"}}])
    with pytest.raises(TikTokTransportError) as caught:
        TikTokPublishingBoundary(http).query_creator_info("secret-token")
    assert "secret-token" not in str(caught.value)


def test_legacy_queued_record_without_per_video_consent_fails_before_network(tmp_path):
    video = tmp_path / "safe.mp4"
    video.write_bytes(b"video")
    http = FakeHttp([])
    upload = SimpleNamespace(local_file_path=str(video), caption="caption", privacy_level="private", allow_comments=False, allow_duet=False, allow_stitch=False)

    with pytest.raises(TikTokTransportError, match="explicit confirmation"):
        TikTokPublishingBoundary(http).initialise({"access_token": "secret-token"}, upload)
    assert http.calls == []
