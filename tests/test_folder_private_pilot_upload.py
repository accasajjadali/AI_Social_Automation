"""One-shot private folder pilot upload is explicit, exact, and non-retrying."""
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.application.folder_private_pilot_upload import (
    FolderPrivatePilotUploadError,
    FolderPrivatePilotUploadService,
)
from app.database.session import create_database, create_session_factory
from app.platforms.youtube_adapter import YouTubeCompletion, YouTubeProgress
from app.repositories.youtube_uploads import YouTubeUploadRepository
from app.security.publishing_credentials import FakeCredentialProvider, CredentialMaterial, CredentialReference
from app.domain.publishing import PublishingAccountReference, PublishingPlatform


class Preparation:
    def __init__(self, upload): self.upload = upload
    def status(self, mapping_id, source_file_id):
        return self.upload if (mapping_id, source_file_id) == ("mapping", "source") else None


class Accounts:
    def __init__(self, account): self.account = account
    def get(self, workspace_id, account_id):
        return self.account if (workspace_id, account_id) == ("workspace", "account") else None


class Connections:
    def get(self, workspace_id, account_id):
        return SimpleNamespace(credential_id="credential") if (workspace_id, account_id) == ("workspace", "account") else None


class Session:
    def __init__(self, events): self.events = iter(events)
    def next_chunk(self): return next(self.events)


class Transport:
    def __init__(self, channel="channel", events=None, verified=True):
        self.channel = channel
        self.events = events or (YouTubeProgress(35), YouTubeCompletion("private-video", "private"))
        self.verified = verified
        self.calls = 0
        self.requests = []
    def channel_id(self, material): return self.channel
    def begin_resumable(self, request, material):
        self.calls += 1
        self.requests.append(request)
        assert request.privacy == "private"
        return Session(self.events)
    def verify_private_video(self, video_id, channel_id, material):
        return self.verified and video_id == "private-video" and channel_id == "channel"
    def verify_scheduled_video(self, video_id, channel_id, publish_at, material):
        return (
            self.verified
            and video_id == "private-video"
            and channel_id == "channel"
            and publish_at == datetime(2026, 8, 14, 1, tzinfo=UTC)
        )


def setup(tmp_path, *, credential=True, transport=None):
    url = f"sqlite:///{tmp_path / 'pilot.db'}"
    create_database(url)
    repo = YouTubeUploadRepository(create_session_factory(url))
    media = tmp_path / "render.mp4"; media.write_bytes(b"rendered")
    upload = repo.create(
        workspace_id="workspace", project_id=None, social_account_id="account",
        job_id=None, schedule_id="fp-schedule", local_video_path=str(media),
        local_thumbnail_path=None, thumbnail_status="not_requested",
        playlist_ids_json="[]", playlist_results_json="{}", title="Private pilot",
        description="Description", tags_json='["tag"]', category_id="22",
        privacy_status="private", upload_status="pending", upload_progress=0,
        file_size_bytes=media.stat().st_size, attempt_count=0, max_attempts=3,
    )
    account = SimpleNamespace(id="account", platform="youtube", status="connected", channel_id="channel")
    credentials = FakeCredentialProvider()
    reference = CredentialReference("credential", PublishingAccountReference("account", PublishingPlatform.YOUTUBE))
    if credential: credentials.store(reference, CredentialMaterial('{"token":"opaque"}'))
    service = FolderPrivatePilotUploadService(
        workspace_id="workspace", preparation=Preparation(upload),
        accounts=Accounts(account), connections=Connections(), credentials=credentials,
        uploads=repo, transport=transport or Transport(),
        now=lambda: datetime(2026, 8, 14, tzinfo=UTC),
        attempt_id=lambda upload: "one-shot",
    )
    return SimpleNamespace(service=service, repo=repo, upload=upload, media=media)


def test_explicit_one_shot_upload_completes_private_and_is_not_repeatable(tmp_path):
    env = setup(tmp_path)
    ready, _ = env.service.readiness("mapping", "source")
    assert ready
    result = env.service.execute_once("mapping", "source", confirmed=True)
    assert result.upload_status == "completed"
    assert result.youtube_video_id == "private-video"
    assert result.youtube_privacy_status == "private"
    assert result.attempt_count == 1 and result.upload_progress == 100
    with pytest.raises(FolderPrivatePilotUploadError, match="already"):
        env.service.execute_once("mapping", "source", confirmed=True)


def test_requires_explicit_confirmation_before_credential_or_transport(tmp_path):
    transport = Transport()
    env = setup(tmp_path, transport=transport)
    with pytest.raises(FolderPrivatePilotUploadError, match="confirmation"):
        env.service.execute_once("mapping", "source", confirmed=False)
    assert transport.calls == 0
    assert env.repo.get_any(env.upload.id).upload_status == "pending"


@pytest.mark.parametrize("mutation", [
    lambda env: setattr(env.upload, "privacy_status", "public"),
    lambda env: setattr(env.upload, "job_id", "job"),
    lambda env: env.media.unlink(),
])
def test_revalidates_exact_private_unqueued_media_before_upload(tmp_path, mutation):
    env = setup(tmp_path)
    mutation(env)
    env.repo.save(env.upload)
    with pytest.raises(FolderPrivatePilotUploadError):
        env.service.execute_once("mapping", "source", confirmed=True)
    assert env.repo.get_any(env.upload.id).attempt_count == 0


def test_ambiguous_failure_is_persisted_and_never_retried_automatically(tmp_path):
    class FailingTransport(Transport):
        def begin_resumable(self, request, material):
            self.calls += 1
            raise TimeoutError("provider secret response")
    transport = FailingTransport()
    env = setup(tmp_path, transport=transport)
    with pytest.raises(FolderPrivatePilotUploadError, match="Automatic retry"):
        env.service.execute_once("mapping", "source", confirmed=True)
    stored = env.repo.get_any(env.upload.id)
    assert stored.upload_status == "interrupted" and stored.attempt_count == 1
    assert "secret" not in stored.safe_error_message
    with pytest.raises(FolderPrivatePilotUploadError, match="cannot be submitted"):
        env.service.execute_once("mapping", "source", confirmed=True)
    assert transport.calls == 1


def test_missing_secure_credential_fails_before_transport(tmp_path):
    env = setup(tmp_path, credential=False)
    ready, message = env.service.readiness("mapping", "source")
    assert not ready and "Reconnect" in message


def test_future_public_time_is_handed_to_verified_private_upload(tmp_path):
    env = setup(tmp_path)
    publish_at = datetime(2026, 8, 14, 1, tzinfo=UTC)

    result = env.service.execute_once(
        "mapping", "source", confirmed=True, publish_at=publish_at
    )

    assert result.youtube_privacy_status == "private"
    assert env.service.transport.requests[0].publish_at == publish_at


def test_past_public_time_is_rejected_before_credential_or_transport(tmp_path):
    transport = Transport()
    env = setup(tmp_path, transport=transport)

    with pytest.raises(FolderPrivatePilotUploadError, match="future"):
        env.service.execute_once(
            "mapping",
            "source",
            confirmed=True,
            publish_at=datetime(2026, 8, 13, tzinfo=UTC),
        )

    assert transport.calls == 0
