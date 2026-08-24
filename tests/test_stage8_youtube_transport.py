from app.platforms.youtube_adapter import GoogleApiYouTubeTransport, YouTubeCompletion, YouTubeTransportRequest
from app.security.publishing_credentials import CredentialMaterial
from pathlib import Path
from datetime import UTC, datetime


class Request:
    def __init__(self): self.calls = 0
    def next_chunk(self):
        self.calls += 1
        return (type("Status", (), {"progress": lambda self: .5})(), None) if self.calls == 1 else (None, {"id": "video_123", "status": {"privacyStatus": "private"}})


class Service:
    def __init__(self): self.request = Request(); self.body = None
    def channels(self): return self
    def list(self, **_): return self
    def execute(self): return {"items": [{"id": "channel"}]}
    def videos(self): return self
    def insert(self, **kwargs): self.body = kwargs; return self.request


def test_google_transport_builds_private_resumable_request_with_fake_client(tmp_path):
    video = tmp_path / "video.mp4"; video.write_bytes(b"video")
    service = Service(); seen = []
    transport = GoogleApiYouTubeTransport(service_factory=lambda credential: service, media_upload_factory=lambda path, resumable: seen.append((path, resumable)) or object())
    request = YouTubeTransportRequest(video, "Title", "Description", "private", "attempt", made_for_kids=True)
    assert transport.channel_id(CredentialMaterial("opaque")) == "channel"
    session = transport.begin_resumable(request, CredentialMaterial("opaque"))
    assert session.next_chunk().completed_percent == 50
    assert session.next_chunk() == YouTubeCompletion("video_123", "private")
    assert seen == [(str(video), True)] and service.body["body"]["status"]["privacyStatus"] == "private"
    assert service.body["body"]["status"]["selfDeclaredMadeForKids"] is True


def test_youtube_transport_rejects_non_boolean_audience_setting(tmp_path):
    video = tmp_path / "video.mp4"; video.write_bytes(b"video")
    try: YouTubeTransportRequest(video, "Title", "", "private", "attempt", made_for_kids="false")
    except ValueError as error: assert "audience" in str(error).lower()
    else: raise AssertionError("non-boolean audience setting was accepted")


def test_google_transport_rejects_nonprivate_without_client_call(tmp_path):
    video = tmp_path / "video.mp4"; video.write_bytes(b"video")
    transport = GoogleApiYouTubeTransport(service_factory=lambda _: (_ for _ in ()).throw(AssertionError()), media_upload_factory=lambda *_: object())
    request = YouTubeTransportRequest(video, "Title", "", "unlisted", "attempt")
    try: transport.begin_resumable(request, CredentialMaterial("opaque"))
    except Exception as error: assert getattr(error, "code", None) == "youtube_privacy"
    else: raise AssertionError("non-private request was accepted")


def test_google_transport_adds_native_public_release_time_to_private_upload(tmp_path):
    video = tmp_path / "video.mp4"; video.write_bytes(b"video")
    service = Service()
    transport = GoogleApiYouTubeTransport(
        service_factory=lambda credential: service,
        media_upload_factory=lambda path, resumable: object(),
    )
    publish_at = datetime(2026, 8, 16, 1, tzinfo=UTC)
    request = YouTubeTransportRequest(
        video, "Title", "Description", "private", "attempt",
        publish_at=publish_at,
    )

    transport.begin_resumable(request, CredentialMaterial("opaque"))

    assert service.body["body"]["status"]["privacyStatus"] == "private"
    assert service.body["body"]["status"]["publishAt"] == "2026-08-16T01:00:00Z"
