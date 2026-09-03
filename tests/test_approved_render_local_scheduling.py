"""Offline approved-render scheduling handoff; no adapters or credentials."""
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.application.approved_render_scheduling import (
    ApprovedRenderSchedulingError,
    ApprovedRenderSchedulingService,
)
from app.application.folder_routing import FolderAccountMapping
from app.application.publishing_queue import PublishingQueueService
from app.application.publishing_scheduler import PublishingSchedulerService
from app.database.session import create_database, create_session_factory
from app.repositories.publishing_queue import PublishingQueueRepository
from app.repositories.publishing_schedules import DesktopPublishingScheduleRepository
from app.scheduler.folder_slots import MappingSlotPlanner


NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


class Routing:
    def __init__(self, *mappings):
        self.mappings = {item.id: item for item in mappings}

    def get_mapping(self, workspace_id, mapping_id):
        item = self.mappings.get(mapping_id)
        return item if workspace_id == "workspace" else None


class Renderer:
    def __init__(self, records):
        self.records = records

    def current_completed(self, workspace_id, mapping_id, source_file_id):
        return self.records.get((workspace_id, mapping_id, source_file_id))


def mapping(identifier="mapping", *, enabled=True, mode="local_desktop", platform="youtube"):
    return FolderAccountMapping(
        identifier,
        "workspace",
        "folder",
        f"account-{identifier}",
        platform,
        f"channel-{identifier}",
        configuration={
            "schedule_policy": {
                "timezone": "UTC",
                "slots": ["13:00", "17:00"],
                "execution_mode": mode,
                "missed_slots": "skip",
            }
        },
        enabled=enabled,
    )


def environment(tmp_path, records, *mappings):
    url = f"sqlite:///{tmp_path / 'schedule.sqlite3'}"
    create_database(url)
    sessions = create_session_factory(url)
    repository = DesktopPublishingScheduleRepository(sessions)
    queue_repository = PublishingQueueRepository(sessions)
    queue = PublishingQueueService(queue_repository)
    clock = [NOW]
    scheduler = PublishingSchedulerService(
        workspace_id="workspace",
        repository=repository,
        queue=queue,
        now=lambda: clock[0],
        claim_token=lambda: "local-claim",
        preflight=lambda _schedule: False,
    )
    routing = Routing(*mappings)
    planner = MappingSlotPlanner(routing, "workspace", now=lambda: clock[0])
    service = ApprovedRenderSchedulingService(
        workspace_id="workspace",
        routing=routing,
        renderer=Renderer(records),
        planner=planner,
        scheduler=scheduler,
    )
    return SimpleNamespace(
        service=service,
        scheduler=scheduler,
        repository=repository,
        queue_repository=queue_repository,
        clock=clock,
    )


def render(identifier):
    return SimpleNamespace(
        id=identifier,
        status="completed",
        output_hash="a" * 64,
        output_path=f"managed/{identifier}.mp4",
    )


def test_completed_render_gets_next_slot_idempotently_and_survives_restart(tmp_path):
    records = {("workspace", "mapping", "source"): render("a" * 40)}
    env = environment(tmp_path, records, mapping())

    first = env.service.schedule("mapping", "source")
    second = env.service.schedule("mapping", "source")

    assert first.id == second.id
    assert first.scheduled_publication_id == f"folder-render-{'a' * 40}"
    assert first.due_at.replace(tzinfo=UTC) == datetime(2026, 1, 1, 13, tzinfo=UTC)
    assert first.timezone_name == "UTC" and first.state == "pending"
    assert env.queue_repository.list("workspace") == []

    restarted = ApprovedRenderSchedulingService(
        workspace_id="workspace",
        routing=env.service.routing,
        renderer=env.service.renderer,
        planner=env.service.planner,
        scheduler=PublishingSchedulerService(
            workspace_id="workspace",
            repository=env.repository,
            queue=PublishingQueueService(env.queue_repository),
            now=lambda: env.clock[0],
            claim_token=lambda: "restart",
            preflight=lambda _schedule: False,
        ),
    )
    assert restarted.schedule("mapping", "source").id == first.id


def test_each_render_uses_next_unoccupied_mapping_slot(tmp_path):
    records = {
        ("workspace", "mapping", "one"): render("1" * 40),
        ("workspace", "mapping", "two"): render("2" * 40),
    }
    env = environment(tmp_path, records, mapping())

    first = env.service.schedule("mapping", "one")
    second = env.service.schedule("mapping", "two")

    assert first.due_at.replace(tzinfo=UTC).hour == 13
    assert second.due_at.replace(tzinfo=UTC).hour == 17
    assert len(env.repository.list("workspace")) == 2


def test_separate_mappings_may_use_the_same_posting_time(tmp_path):
    records = {
        ("workspace", "one", "source-one"): render("1" * 40),
        ("workspace", "two", "source-two"): render("2" * 40),
    }
    env = environment(tmp_path, records, mapping("one"), mapping("two"))

    one = env.service.schedule("one", "source-one")
    two = env.service.schedule("two", "source-two")

    assert one.due_at.replace(tzinfo=UTC) == two.due_at.replace(tzinfo=UTC)


@pytest.mark.parametrize(
    ("configured", "records", "message"),
    [
        (mapping(enabled=False), {("workspace", "mapping", "source"): render("a" * 40)}, "paused"),
        (mapping(mode="platform_native"), {("workspace", "mapping", "source"): render("a" * 40)}, "local-desktop"),
        (mapping(), {}, "Render"),
    ],
)
def test_schedule_fails_closed_without_local_current_completed_render(
    tmp_path, configured, records, message
):
    env = environment(tmp_path, records, configured)
    with pytest.raises(ApprovedRenderSchedulingError, match=message):
        env.service.schedule("mapping", "source")
    assert env.repository.list("workspace") == ()
    assert env.queue_repository.list("workspace") == []


def test_due_local_schedule_still_cannot_enqueue_or_dispatch_remotely(tmp_path):
    records = {("workspace", "mapping", "source"): render("a" * 40)}
    env = environment(tmp_path, records, mapping())
    item = env.service.schedule("mapping", "source")

    assert env.scheduler.tick() == ()
    env.clock[0] = item.due_at.replace(tzinfo=UTC) + timedelta(seconds=1)
    assert env.scheduler.tick() == ()
    assert env.repository.get("workspace", item.id).state == "failed"
    assert env.queue_repository.list("workspace") == []


def test_tiktok_platform_native_render_gets_durable_cloud_handoff_slot(tmp_path):
    records = {("workspace", "mapping", "source"): render("t" * 40)}
    env = environment(
        tmp_path,
        records,
        mapping(mode="platform_native", platform="tiktok"),
    )

    item = env.service.schedule("mapping", "source")

    assert item.due_at.replace(tzinfo=UTC) == datetime(2026, 1, 1, 13, tzinfo=UTC)
    assert item.state == "pending"
    assert env.queue_repository.list("workspace") == []
