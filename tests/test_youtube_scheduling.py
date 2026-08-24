"""Durable, mocked coverage for scheduled YouTube uploads; no network calls."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from app.cli import build_parser
from app.database.session import create_database, create_session_factory
from app.repositories.schedules import ScheduleRunRepository
from app.services.schedules import ScheduleService
from app.services.youtube_uploads import YouTubeUploadService


class Uploads:
    def __init__(self): self.items = {}
    def create(self, **data):
        item = SimpleNamespace(id=f"upload-{len(self.items) + 1}", attempt_count=0,
            upload_progress=0, schedule_id=None, **data)
        self.items[item.id] = item
        return item
    def get(self, workspace_id, upload_id):
        item = self.items.get(upload_id)
        return item if item and item.workspace_id == workspace_id else None
    def save(self, item): self.items[item.id] = item


class Schedules:
    def __init__(self): self.items = {}
    def create(self, **data):
        item = SimpleNamespace(id=f"schedule-{len(self.items) + 1}", status="active",
            is_active=True, youtube_upload_id=None, **data)
        self.items[item.id] = item
        return item
    def due(self, now, limit):
        return [item for item in self.items.values() if item.is_active and item.status == "active"
                and item.next_run_at <= now][:limit]
    def save(self, item): self.items[item.id] = item
    def cancel(self, workspace_id, schedule_id):
        item = self.items[schedule_id]; item.status = "cancelled"; item.is_active = False; return item


class Runs:
    def __init__(self): self.items = {}
    def exists_for_occurrence(self, schedule_id, occurrence): return (schedule_id, occurrence) in self.items
    def create_for_occurrence(self, schedule, occurrence, job_id):
        item = SimpleNamespace(id=f"run-{len(self.items) + 1}", schedule_id=schedule.id, scheduled_occurrence_at=occurrence,
            job_id=job_id, youtube_upload_id=schedule.youtube_upload_id)
        self.items[(schedule.id, occurrence)] = item
        return item
    def save(self, item): self.items[(item.schedule_id, item.scheduled_occurrence_at)] = item
    def delete(self, run_id):
        for key, item in list(self.items.items()):
            if item.id == run_id: del self.items[key]


class Queue:
    def __init__(self): self.items = []
    def enqueue(self, user, workspace, job_type, payload, project=None):
        item = SimpleNamespace(id=f"job-{len(self.items) + 1}", job_type=job_type, payload=payload,
            status="pending")
        self.items.append(item)
        return item


@pytest.fixture
def scheduled_env(tmp_path):
    uploads, schedules, runs, queue = Uploads(), Schedules(), Runs(), Queue()
    user = SimpleNamespace(id="user-1", is_active=True, is_superuser=True)
    workspace = SimpleNamespace(id="workspace-1")
    project = SimpleNamespace(id="project-1", workspace_id=workspace.id)
    account = SimpleNamespace(id="account-1", workspace_id=workspace.id, platform="youtube",
        status="connected", channel_id="UCmock")
    settings = SimpleNamespace(supported_video_extensions=[".mp4"], youtube_default_category_id="22",
        youtube_upload_max_attempts=3, youtube_upload_chunk_size=1024,
        youtube_upload_progress_step=10)
    services = SimpleNamespace(workspaces=SimpleNamespace(resolve=lambda _id: workspace),
        projects=SimpleNamespace(resolve=lambda _ws, _id: project), users=SimpleNamespace(get=lambda _id: user),
        queue=queue, youtube_uploads=uploads, settings=settings, schedules=schedules)
    scheduler = ScheduleService(schedules, runs, services)
    services.schedule_service = scheduler
    upload_service = YouTubeUploadService(uploads, services)
    video = tmp_path / "scheduled.mp4"; video.write_bytes(b"video")
    return SimpleNamespace(uploads=uploads, schedules=schedules, runs=runs, queue=queue, services=services,
        scheduler=scheduler, upload_service=upload_service, user=user, workspace=workspace,
        project=project, account=account, video=video)


def schedule(env, publish_at="2035-08-01 09:00", timezone_name="America/Los_Angeles"):
    return env.upload_service.schedule(env.user, env.workspace, env.account, env.video, "Scheduled video",
        publish_at, timezone_name, env.project, "description", ["nature"])


def test_valid_future_schedule_is_pending_and_persisted(scheduled_env):
    upload, item = schedule(scheduled_env)
    assert upload.upload_status == "pending"
    assert item.youtube_upload_id == upload.id and upload.schedule_id == item.id


def test_scheduled_upload_retains_thumbnail_and_playlists(scheduled_env):
    thumbnail = scheduled_env.video.with_name("thumbnail.png"); thumbnail.write_bytes(b"image")
    upload, _ = scheduled_env.upload_service.schedule(scheduled_env.user, scheduled_env.workspace,
        scheduled_env.account, scheduled_env.video, "Scheduled video", "2035-08-01 09:00",
        "America/Los_Angeles", scheduled_env.project, thumbnail=thumbnail, playlists=["one", " two ", "one"])
    assert upload.local_thumbnail_path == str(thumbnail) and json.loads(upload.playlist_ids_json) == ["one", "two"]


def test_schedule_rejects_missing_video(scheduled_env):
    with pytest.raises(ValueError, match="not found"):
        scheduled_env.upload_service.schedule(scheduled_env.user, scheduled_env.workspace, scheduled_env.account,
            scheduled_env.video.with_name("missing.mp4"), "Title", "2035-08-01 09:00", "UTC", scheduled_env.project)


def test_schedule_rejects_past_publish_time(scheduled_env):
    with pytest.raises(ValueError, match="future"):
        schedule(scheduled_env, "2020-01-01 09:00")


def test_schedule_rejects_invalid_timezone(scheduled_env):
    with pytest.raises(ValueError, match="Invalid IANA timezone"):
        schedule(scheduled_env, timezone_name="Not/AZone")


def test_local_time_converts_to_utc_and_preserves_timezone(scheduled_env):
    _, item = schedule(scheduled_env)
    assert item.timezone == "America/Los_Angeles"
    assert item.next_run_at == datetime(2035, 8, 1, 16, 0, tzinfo=timezone.utc)


def test_schedule_payload_contains_only_safe_identifiers(scheduled_env):
    upload, item = schedule(scheduled_env)
    payload = json.loads(item.job_payload)
    assert payload == {"workspace_id": "workspace-1", "social_account_id": "account-1", "youtube_upload_id": upload.id}
    assert not any(word in json.dumps(payload).lower() for word in ("token", "secret", "credential"))


def test_future_schedule_is_not_dispatched_early(scheduled_env):
    _, item = schedule(scheduled_env)
    assert scheduled_env.scheduler.process_due(10, item.next_run_at - timedelta(seconds=1)) == []
    assert not scheduled_env.queue.items


def test_due_schedule_dispatches_original_upload_and_records_occurrence(scheduled_env):
    upload, item = schedule(scheduled_env)
    assert scheduled_env.scheduler.process_due(10, item.next_run_at) == [item.id]
    assert upload.upload_status == "queued" and upload.job_id == "job-1"
    assert scheduled_env.queue.items[0].payload["youtube_upload_id"] == upload.id
    assert next(iter(scheduled_env.runs.items.values())).youtube_upload_id == upload.id


def test_scheduled_payload_reaches_registered_worker_handler_without_new_upload(scheduled_env):
    from app.workers.handlers.youtube_upload_video import youtube_upload_video
    upload, item = schedule(scheduled_env)
    scheduled_env.scheduler.process_due(10, item.next_run_at)
    payload = scheduled_env.queue.items[0].payload
    def perform(upload_id):
        assert upload_id == upload.id
        upload.upload_status = "uploading"  # Worker-owned transition; Google is never called here.
        upload.youtube_video_id = "mock-video"; upload.youtube_video_url = "https://www.youtube.com/watch?v=mock-video"
        upload.upload_status = "completed"
        return upload
    context = SimpleNamespace(services=SimpleNamespace(youtube_upload_service=SimpleNamespace(perform=perform)))
    result = youtube_upload_video(context, SimpleNamespace(workspace_id=scheduled_env.workspace.id), payload)
    assert result["youtube_upload_id"] == upload.id and result["status"] == "completed"


def test_missed_schedule_dispatches_after_restart(scheduled_env):
    _, item = schedule(scheduled_env)
    restarted = ScheduleService(scheduled_env.schedules, scheduled_env.runs, scheduled_env.services)
    assert restarted.process_due(10, item.next_run_at + timedelta(days=2)) == [item.id]


def test_repeated_scheduler_execution_is_idempotent(scheduled_env):
    _, item = schedule(scheduled_env)
    due_at = item.next_run_at
    scheduled_env.scheduler.process_due(10, due_at)
    scheduled_env.scheduler.process_due(10, due_at + timedelta(minutes=1))
    assert len(scheduled_env.queue.items) == 1 and len(scheduled_env.runs.items) == 1


def test_cancelled_schedule_is_not_dispatched(scheduled_env):
    upload, item = schedule(scheduled_env)
    scheduled_env.schedules.cancel(scheduled_env.workspace.id, item.id)
    assert scheduled_env.scheduler.process_due(10, item.next_run_at) == []
    assert upload.upload_status == "pending" and not scheduled_env.queue.items


def test_immediate_upload_remains_queued_without_schedule(scheduled_env):
    upload, job = scheduled_env.upload_service.queue(scheduled_env.user, scheduled_env.workspace,
        scheduled_env.account, scheduled_env.video, "Immediate")
    assert upload.upload_status == "queued" and upload.schedule_id is None and job.id == "job-1"


def test_durable_schedule_run_unique_occurrence_constraint(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'scheduler.sqlite3'}"
    create_database(database_url)
    runs = ScheduleRunRepository(create_session_factory(database_url))
    occurrence = datetime(2035, 1, 1, tzinfo=timezone.utc)
    item = SimpleNamespace(id="schedule", workspace_id="workspace", project_id="project", youtube_upload_id="upload")
    runs.create_for_occurrence(item, occurrence, "job-1")
    with pytest.raises(IntegrityError):
        runs.create_for_occurrence(item, occurrence, "job-2")


def test_schedule_cli_parser_accepts_required_arguments():
    args = build_parser().parse_args(["youtube", "schedule", "--workspace", "w", "--project", "p",
        "--account", "a", "--file", "video.mp4", "--title", "Title", "--publish-at", "2035-08-01 09:00",
        "--timezone", "UTC"])
    assert args.sub == "schedule" and args.privacy == "private"


def test_schedule_cli_missing_required_options_is_useful(capsys):
    with pytest.raises(SystemExit) as error:
        build_parser().parse_args(["youtube", "schedule", "--workspace", "w"])
    assert error.value.code == 2 and "--account" in capsys.readouterr().err


def test_schedule_service_failure_returns_nonzero_cli_exit(monkeypatch, capsys, scheduled_env):
    import app.cli as cli
    fake = SimpleNamespace(auth=SimpleNamespace(current_user=lambda: scheduled_env.user),
        workspaces=SimpleNamespace(resolve=lambda _value: scheduled_env.workspace),
        projects=SimpleNamespace(resolve=lambda _workspace_id, _value: scheduled_env.project),
        account_service=SimpleNamespace(get=lambda _user, _workspace, _account: scheduled_env.account),
        youtube_upload_service=SimpleNamespace(schedule=lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("Invalid IANA timezone: bad/timezone"))))
    monkeypatch.setattr(cli.ServiceContainer, "build", lambda _settings: fake)
    monkeypatch.setattr(cli, "load_settings", lambda: object())
    result = cli.main(["youtube", "schedule", "--workspace", "w", "--project", "p", "--account", "a",
        "--file", "video.mp4", "--title", "Title", "--publish-at", "2035-08-01 09:00", "--timezone", "UTC"])
    assert result == 1 and "[FAIL] YouTube schedule: Invalid IANA timezone" in capsys.readouterr().out
