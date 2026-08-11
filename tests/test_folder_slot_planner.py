from dataclasses import replace
from datetime import UTC, datetime

import pytest

from app.application.folder_routing import FolderAccountMapping, FolderRoutingError
from app.scheduler.folder_slots import (
    DEFAULT_PUBLISHING_SLOTS,
    MappingSlotPlanner,
    ScheduleExecutionMode,
    policy_from_configuration,
)


class _Routing:
    def __init__(self, *mappings):
        self.items = {item.id: item for item in mappings}

    def get_mapping(self, workspace_id, mapping_id):
        item = self.items.get(mapping_id)
        return item if item is not None and item.workspace_id == workspace_id else None


def _mapping(identifier="map-a", account="account-a", destination="channel-a", configuration=None):
    return FolderAccountMapping(
        identifier,
        "workspace",
        "folder",
        account,
        "youtube",
        destination,
        configuration=configuration or {},
    )


def test_default_slots_are_deterministic_local_only_and_mapping_scoped():
    routing = _Routing(
        _mapping(),
        _mapping("map-b", "account-b", "channel-b", {"schedule_timezone": "America/Los_Angeles"}),
    )
    planner = MappingSlotPlanner(
        routing,
        "workspace",
        now=lambda: datetime(2026, 1, 15, 8, 30, tzinfo=UTC),
    )

    first = planner.plan("map-a")
    second = planner.plan("map-a")
    other = planner.plan("map-b")

    assert first == second
    assert tuple(item.local_time.strftime("%H:%M") for item in first) == DEFAULT_PUBLISHING_SLOTS
    assert {item.mapping_id for item in first} == {"map-a"}
    assert {item.account_id for item in first} == {"account-a"}
    assert {item.destination_identity for item in first} == {"channel-a"}
    assert {item.mapping_id for item in other} == {"map-b"}
    assert all(item.execution_mode is ScheduleExecutionMode.LOCAL_DESKTOP for item in first)
    assert all("laptop must be running" in item.reliability_label for item in first)


def test_custom_slots_are_sorted_unique_and_one_output_per_slot():
    mapping = _mapping(configuration={
        "schedule_policy": {
            "timezone": "UTC",
            "slots": ["19:00", "09:00", "13:00", "09:00"],
            "missed_slots": "skip",
            "execution_mode": "local_desktop",
        }
    })
    planner = MappingSlotPlanner(
        _Routing(mapping),
        "workspace",
        now=lambda: datetime(2026, 1, 1, 12, 0, tzinfo=UTC),
    )

    slots = planner.plan("map-a", count=4)

    assert [item.local_time.isoformat() for item in slots] == [
        "2026-01-01T13:00:00+00:00",
        "2026-01-01T19:00:00+00:00",
        "2026-01-02T09:00:00+00:00",
        "2026-01-02T13:00:00+00:00",
    ]
    assert len({item.due_at_utc for item in slots}) == 4


def test_dst_gap_is_skipped_and_repeat_hour_chooses_earliest_real_instant():
    gap = _mapping(configuration={
        "schedule_policy": {"timezone": "America/New_York", "slots": ["02:30"]}
    })
    gap_planner = MappingSlotPlanner(
        _Routing(gap),
        "workspace",
        now=lambda: datetime(2026, 3, 8, 6, 0, tzinfo=UTC),
    )
    assert gap_planner.plan("map-a", count=1)[0].local_time.isoformat() == "2026-03-09T02:30:00-04:00"

    repeat = replace(gap, configuration={
        "schedule_policy": {"timezone": "America/New_York", "slots": ["01:30"]}
    })
    repeat_planner = MappingSlotPlanner(
        _Routing(repeat),
        "workspace",
        now=lambda: datetime(2026, 11, 1, 4, 0, tzinfo=UTC),
    )
    occurrence = repeat_planner.plan("map-a", count=1)[0]
    assert occurrence.local_time.fold == 0
    assert occurrence.due_at_utc == datetime(2026, 11, 1, 5, 30, tzinfo=UTC)


def test_platform_native_mode_is_never_presented_as_verified():
    policy = policy_from_configuration({
        "schedule_policy": {
            "timezone": "UTC",
            "slots": ["09:00"],
            "execution_mode": "platform_native",
        }
    })
    assert policy.execution_mode is ScheduleExecutionMode.PLATFORM_NATIVE
    assert "requires a verified" in policy.reliability_label


@pytest.mark.parametrize(
    "configuration",
    [
        {"schedule_timezone": "Not/A_Zone"},
        {"schedule_slots": []},
        {"schedule_slots": "09:00"},
        {"schedule_slots": ["9am"]},
        {"schedule_mode": "remote_magic"},
        {"missed_slot_policy": "publish_everything"},
    ],
)
def test_invalid_policy_fails_closed(configuration):
    with pytest.raises((FolderRoutingError, ValueError)):
        policy_from_configuration(configuration)
