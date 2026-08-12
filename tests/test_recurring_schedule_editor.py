from datetime import UTC, datetime

from app.application.folder_routing import FolderAccountMapping
from app.application.folder_workflow import FolderWorkflowController
from app.domain.publishing import PublishingPlatform
from app.scheduler.folder_slots import MappingSlotPlanner


class _Routing:
    def __init__(self):
        self.mapping = FolderAccountMapping(
            "mapping", "workspace", "folder", "account", PublishingPlatform.YOUTUBE, "channel"
        )

    def get_mapping(self, workspace_id, mapping_id):
        return self.mapping if (workspace_id, mapping_id) == ("workspace", "mapping") else None

    def list_mappings(self, workspace_id, include_retired=False):
        return (self.mapping,) if workspace_id == "workspace" else ()

    def update_mapping_configuration(self, workspace_id, mapping_id, configuration):
        assert (workspace_id, mapping_id) == ("workspace", "mapping")
        self.mapping = FolderAccountMapping(
            self.mapping.id, self.mapping.workspace_id, self.mapping.source_folder_id,
            self.mapping.account_id, self.mapping.platform, self.mapping.destination_identity,
            self.mapping.channel_profile_id, configuration, self.mapping.enabled,
        )
        return self.mapping


def test_recurring_schedule_configuration_persists_and_drives_future_slots():
    routing = _Routing()
    planner = MappingSlotPlanner(
        routing, "workspace", now=lambda: datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
    )
    controller = FolderWorkflowController(routing, object(), "workspace", slot_planner=planner)

    controller.configure_schedule(
        "mapping", timezone_name="UTC", slots=("17:00", "09:00"),
        execution_mode="local_desktop", missed_slot_policy="skip",
    )

    policy = controller.schedule_policy("mapping")
    assert policy.slots == ("09:00", "17:00")
    assert routing.mapping.configuration["schedule_policy"]["slots"] == ["09:00", "17:00"]
    assert [item.local_time.strftime("%H:%M") for item in controller.schedule_preview("mapping", count=3)] == ["09:00", "17:00", "09:00"]
