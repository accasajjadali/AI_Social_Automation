from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.application.folder_routing import MappingFileState
from app.application.folder_scheduled_private_uploads import (
    FolderScheduledPrivateUploadError,
    FolderScheduledPrivateUploadService,
)
from app.domain.publishing import PublishingPlatform


NOW = datetime(2026, 8, 15, 20, tzinfo=UTC)


class Routing:
    def __init__(self):
        self.mapping = SimpleNamespace(
            id="mapping", enabled=True, platform=PublishingPlatform.YOUTUBE,
            account_id="account", configuration={},
        )
        self.source = SimpleNamespace(
            id="source", mapping_id="mapping", state=MappingFileState.QUEUED
        )
        self.transitions = []

    def get_mapping(self, workspace_id, mapping_id):
        return self.mapping if (workspace_id, mapping_id) == ("workspace", "mapping") else None

    def list_mappings(self, workspace_id): return (self.mapping,)
    def list_source_files(self, workspace_id, mapping_id): return (self.source,)

    def update_mapping_configuration(self, workspace_id, mapping_id, configuration):
        self.mapping.configuration = configuration
        return self.mapping

    def transition_source_file(self, workspace_id, source_id, state, **kwargs):
        self.transitions.append((state, kwargs.get("remote_post_id")))
        self.source.state = state
        return self.source


class ScheduleRepository:
    def save(self, item): return item


class Scheduler:
    repository = ScheduleRepository()
    def __init__(self, schedule): self.schedule = schedule
    def complete(self, schedule_id):
        assert schedule_id == self.schedule.id and self.schedule.state == "dispatched"
        self.schedule.state = "completed"
        return self.schedule


class Uploader:
    def __init__(self, pilot): self.pilot, self.calls = pilot, 0
    def execute_once(self, mapping_id, source_file_id, *, confirmed, publish_at=None):
        assert confirmed is True
        self.calls += 1
        self.publish_at = publish_at
        self.pilot.upload_status = "completed"
        self.pilot.attempt_count = 1
        self.pilot.youtube_privacy_status = "private"
        self.pilot.youtube_video_id = "scheduled-private-video"
        return self.pilot


def setup(*, due_at=NOW, upload_status="completed"):
    routing = Routing()
    pilot = SimpleNamespace(
        upload_status=upload_status,
        youtube_privacy_status="private" if upload_status == "completed" else None,
        youtube_video_id="verified-private-pilot" if upload_status == "completed" else None,
        social_account_id="account",
        attempt_count=1 if upload_status == "completed" else 0,
    )
    preparation = SimpleNamespace(
        status=lambda *_args: pilot,
        prepare=lambda *_args: pilot,
    )
    schedule = SimpleNamespace(
        id="schedule", state="pending", due_at=due_at,
        dispatched_at=None, claim_token=None,
    )
    uploader = Uploader(pilot)
    render_scheduler = SimpleNamespace(
        status=lambda *_args: schedule,
        scheduler=Scheduler(schedule),
    )
    service = FolderScheduledPrivateUploadService(
        workspace_id="workspace", routing=routing, preparation=preparation,
        uploader=uploader, render_scheduler=render_scheduler, now=lambda: NOW,
    )
    return SimpleNamespace(
        service=service, routing=routing, pilot=pilot, schedule=schedule,
        uploader=uploader,
    )


def test_enable_requires_explicit_confirmation_and_verified_private_pilot():
    env = setup()
    with pytest.raises(FolderScheduledPrivateUploadError, match="confirmation"):
        env.service.enable("mapping", "source", confirmed=False)

    assert env.service.enable("mapping", "source", confirmed=True).enabled
    assert env.routing.mapping.configuration["youtube_scheduled_private_uploads"] == {
        "enabled": True,
        "user_confirmed": True,
        "privacy": "private",
        "execution_mode": "local_desktop",
        "verified_pilot_video_id": "verified-private-pilot",
    }


def test_due_completed_pilot_is_reconciled_without_duplicate_upload():
    env = setup()
    env.service.enable("mapping", "source", confirmed=True)

    events = env.service.tick()

    assert events[0].state == "completed"
    assert env.uploader.calls == 0
    assert env.schedule.state == "completed"
    assert env.routing.source.state is MappingFileState.PUBLISHED
    assert env.routing.transitions[-1] == (
        MappingFileState.PUBLISHED, "verified-private-pilot"
    )
    assert env.service.tick() == ()


def test_future_schedule_does_not_read_credential_or_upload():
    env = setup(due_at=NOW + timedelta(hours=1))
    env.service.enable("mapping", "source", confirmed=True)

    assert env.service.tick() == ()
    assert env.uploader.calls == 0
    assert env.schedule.state == "pending"


def test_due_pending_record_uploads_private_once_after_persisted_opt_in():
    env = setup()
    env.service.enable("mapping", "source", confirmed=True)
    env.pilot.upload_status = "pending"
    env.pilot.attempt_count = 0
    env.pilot.youtube_video_id = None
    env.pilot.youtube_privacy_status = None

    events = env.service.tick()

    assert events[0].state == "completed"
    assert env.uploader.calls == 1
    assert env.pilot.youtube_privacy_status == "private"
    assert env.schedule.state == "completed"
    assert env.routing.transitions[-1] == (
        MappingFileState.PUBLISHED, "scheduled-private-video"
    )


def test_disable_is_persistent_and_prevents_due_dispatch():
    env = setup()
    env.service.enable("mapping", "source", confirmed=True)
    assert not env.service.disable("mapping").enabled

    assert env.service.tick() == ()
    assert env.schedule.state == "pending"
    assert env.uploader.calls == 0


def test_public_mode_uploads_early_and_hands_future_release_to_youtube():
    due_at = NOW + timedelta(hours=1)
    env = setup(due_at=due_at)
    env.service.enable("mapping", "source", confirmed=True)
    status = env.service.enable_public("mapping", "source", confirmed=True)
    env.pilot.upload_status = "pending"
    env.pilot.attempt_count = 0
    env.pilot.youtube_video_id = None
    env.pilot.youtube_privacy_status = None

    events = env.service.tick()

    assert status.public_enabled
    assert env.uploader.calls == 1
    assert env.uploader.publish_at == due_at
    assert "PUBLIC" in events[0].message
    assert env.schedule.state == "completed"


def test_public_mode_blocks_a_missed_slot_instead_of_publishing_immediately():
    env = setup(due_at=NOW - timedelta(minutes=1))
    env.service.enable("mapping", "source", confirmed=True)
    env.service.enable_public("mapping", "source", confirmed=True)

    events = env.service.tick()

    assert events[0].state == "blocked"
    assert env.uploader.calls == 0
    assert env.schedule.state == "pending"
