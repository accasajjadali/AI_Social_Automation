"""Private YouTube pilot preparation is persistent and completely offline."""
from datetime import UTC, datetime
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.application.folder_routing import FolderAccountMapping, MappingSourceFile
from app.application.folder_youtube_pilot import (
    FolderYouTubePilotError,
    FolderYouTubePilotPreparationService,
)
from app.application.video_vision_analysis import VideoVisionDraft
from app.database.session import create_database, create_session_factory
from app.repositories.youtube_uploads import YouTubeUploadRepository


DRAFT = VideoVisionDraft(
    "A nature reveal",
    "Wait for the final reveal",
    "Amazing Nature Art Reveal",
    "Watch this handmade nature artwork come together.",
    ("nature art", "handmade", "satisfying", "reveal", "shorts"),
    ("#NatureArt", "#Satisfying", "#Shorts"),
    "Keep the source unchanged.",
)


class Routing:
    def __init__(self, mapping, source):
        self.mapping, self.source = mapping, source

    def get_mapping(self, workspace_id, mapping_id):
        return self.mapping if (workspace_id, mapping_id) == ("workspace", "mapping") else None

    def list_source_files(self, workspace_id, mapping_id):
        return (self.source,) if (workspace_id, mapping_id) == ("workspace", "mapping") else ()


class Reviews:
    def __init__(self, review):
        self.review = review

    def get(self, workspace_id, mapping_id, source_file_id):
        return self.review


class Renderer:
    def __init__(self, render):
        self.render = render

    def current_completed(self, workspace_id, mapping_id, source_file_id):
        return self.render


class Scheduler:
    def __init__(self, schedule):
        self.schedule = schedule

    def status(self, mapping_id, source_file_id):
        return self.schedule


class Accounts:
    def __init__(self, account):
        self.account = account

    def get(self, workspace_id, account_id):
        return self.account if (workspace_id, account_id) == ("workspace", "account") else None


def setup(tmp_path, *, account_status="connected", channel_id="UC-real-channel-id"):
    url = f"sqlite:///{tmp_path / 'pilot.sqlite3'}"
    create_database(url)
    sessions = create_session_factory(url)
    uploads = YouTubeUploadRepository(sessions)
    output = tmp_path / "rendered.mp4"
    output.write_bytes(b"rendered-video")
    mapping = FolderAccountMapping(
        "mapping", "workspace", "folder", "account", "youtube", "channel"
    )
    source = MappingSourceFile(
        "source", "workspace", "mapping", "fingerprint", str(tmp_path / "source.mp4")
    )
    review = SimpleNamespace(
        approved=True,
        source_fingerprint="fingerprint",
        draft=DRAFT,
    )
    render = SimpleNamespace(
        id="render-id",
        status="completed",
        output_hash="a" * 64,
        output_path=str(output),
    )
    schedule = SimpleNamespace(
        id="folder-schedule",
        state="pending",
        due_at=datetime(2026, 8, 14, 9, tzinfo=UTC),
    )
    account = SimpleNamespace(
        id="account",
        platform="youtube",
        account_identifier="channel",
        status=account_status,
        channel_id=channel_id,
    )
    service = FolderYouTubePilotPreparationService(
        workspace_id="workspace",
        routing=Routing(mapping, source),
        reviews=Reviews(review),
        renderer=Renderer(render),
        render_scheduler=Scheduler(schedule),
        accounts=Accounts(account),
        uploads=uploads,
        settings=SimpleNamespace(
            youtube_default_category_id="22",
            youtube_upload_max_attempts=3,
        ),
    )
    return SimpleNamespace(
        service=service,
        uploads=uploads,
        review=review,
        render=render,
        schedule=schedule,
        account=account,
        output=output,
    )


def test_prepares_exact_private_upload_metadata_without_queue_or_google(tmp_path):
    env = setup(tmp_path)
    item = env.service.prepare("mapping", "source")

    assert item.privacy_status == "private"
    assert item.upload_status == "pending"
    assert item.job_id is None and item.project_id is None
    assert item.local_video_path == str(env.output)
    assert item.social_account_id == "account"
    assert item.title == DRAFT.title
    assert item.description == DRAFT.description + "\n\n" + " ".join(DRAFT.hashtags)
    assert json.loads(item.tags_json) == [
        "nature art", "handmade", "satisfying", "reveal", "shorts",
        "NatureArt", "Satisfying", "Shorts",
    ]
    assert item.category_id == "22"
    assert item.file_size_bytes == len(b"rendered-video")
    assert item.youtube_video_id is None and item.youtube_video_url is None


def test_preparation_is_idempotent_and_reconstructs_after_restart(tmp_path):
    env = setup(tmp_path)
    first = env.service.prepare("mapping", "source")
    second = env.service.prepare("mapping", "source")

    assert first.id == second.id
    assert len(env.uploads.list("workspace")) == 1
    assert env.service.status("mapping", "source").id == first.id


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda env: setattr(env.review, "approved", False), "approved"),
        (lambda env: setattr(env.review, "source_fingerprint", "stale"), "current completed"),
        (lambda env: setattr(env.service.renderer, "render", None), "current completed"),
        (lambda env: setattr(env.schedule, "state", "cancelled"), "future local schedule"),
        (lambda env: setattr(env.account, "status", "configured"), "channel"),
        (lambda env: setattr(env.account, "channel_id", ""), "channel"),
        (lambda env: env.output.unlink(), "unavailable"),
    ],
)
def test_preparation_fails_closed_without_exact_current_identity(
    tmp_path, mutation, message
):
    env = setup(tmp_path)
    mutation(env)
    with pytest.raises(FolderYouTubePilotError, match=message):
        env.service.prepare("mapping", "source")
    assert env.uploads.list("workspace") == []


def test_preparation_never_imports_google_or_reads_credentials(tmp_path, monkeypatch):
    env = setup(tmp_path)
    imported = __import__

    def guarded(name, *args, **kwargs):
        if name.startswith("google"):
            raise AssertionError("Google must not be imported during preparation")
        return imported(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", guarded)
    item = env.service.prepare("mapping", "source")
    assert item.job_id is None and item.upload_status == "pending"
