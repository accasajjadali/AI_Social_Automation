"""Mapping-scoped local Folder-to-Publish workflow orchestration.

The controller is intentionally transport-free.  Stage execution is injected so
the desktop can display truthful unavailable states while deterministic local
workers can drive the same lifecycle in tests or future local integrations.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from app.application.folder_routing import AutomationRunState, FolderAutomationRun, MappingFileState


class FolderWorkflowError(ValueError):
    """Sanitized workflow error safe for desktop presentation."""


@dataclass(frozen=True)
class WorkflowItem:
    mapping_id: str
    account_id: str
    source_file_id: str
    source_state: str
    eligibility: str
    safe_error: str | None = None


class FolderWorkflowController:
    """One mapping at a time; repeated starts reuse one local active run."""

    def __init__(self, routing, scanner, workspace_id: str, processor=None, slot_planner=None):
        self._routing, self._scanner, self._workspace_id, self._processor = routing, scanner, workspace_id, processor
        self._slot_planner = slot_planner

    def mappings(self):
        return self._routing.list_mappings(self._workspace_id)

    def refresh(self, mapping_id: str) -> tuple[WorkflowItem, ...]:
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        if mapping is None:
            raise FolderWorkflowError("The selected folder mapping is unavailable.")
        return tuple(
            WorkflowItem(mapping.id, mapping.account_id, source.id, source.state.value, self._eligibility(source.id), source.safe_error_code)
            for source in self._routing.list_source_files(self._workspace_id, mapping.id)
        )

    def scan(self, mapping_id: str):
        if self._routing.get_mapping(self._workspace_id, mapping_id) is None:
            raise FolderWorkflowError("The selected folder mapping is unavailable.")
        return self._scanner.scan_mapping(self._workspace_id, mapping_id)

    def start(self, mapping_id: str, source_file_id: str) -> FolderAutomationRun:
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        source = next((item for item in self._routing.list_source_files(self._workspace_id, mapping_id) if item.id == source_file_id), None)
        if mapping is None or source is None:
            raise FolderWorkflowError("The selected video is unavailable for this mapping.")
        if not mapping.enabled:
            raise FolderWorkflowError("This folder mapping is paused.")
        active = next((run for run in self._routing.list_runs(self._workspace_id, mapping_id) if run.state in {AutomationRunState.CREATED, AutomationRunState.RUNNING}), None)
        if active is not None:
            return active
        if source.state not in {MappingFileState.DISCOVERED, MappingFileState.FAILED}:
            raise FolderWorkflowError("This video cannot be started from its current state.")
        run = self._routing.create_run(FolderAutomationRun(uuid4().hex, self._workspace_id, mapping_id, AutomationRunState.CREATED))
        if source.state is MappingFileState.DISCOVERED:
            self._routing.transition_source_file(self._workspace_id, source.id, MappingFileState.QUEUED)
        if self._processor is not None:
            try:
                self._processor.run(self._workspace_id, mapping, source, run)
            except Exception as error:
                # Do not surface arbitrary tool/provider text.
                raise FolderWorkflowError("Local processing could not be started. Review the video status and retry.") from error
        return run

    def schedule_policy(self, mapping_id: str):
        if self._slot_planner is None:
            raise FolderWorkflowError("Mapping schedule planning is unavailable.")
        try:
            return self._slot_planner.policy_for(mapping_id)
        except Exception as error:
            raise FolderWorkflowError("The mapping schedule could not be resolved.") from error

    def configure_schedule(
        self,
        mapping_id: str,
        *,
        timezone_name: str,
        slots,
        execution_mode: str = "local_desktop",
        missed_slot_policy: str = "skip",
    ):
        """Persist a validated recurring policy on one exact folder/account mapping."""
        from app.scheduler.folder_slots import MappingSchedulePolicy

        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        if mapping is None:
            raise FolderWorkflowError("The selected folder mapping is unavailable.")
        try:
            policy = MappingSchedulePolicy(
                timezone_name=timezone_name.strip(),
                slots=tuple(slots),
                execution_mode=execution_mode,
                missed_slot_policy=missed_slot_policy,
            )
            configuration = dict(mapping.configuration)
            configuration["schedule_policy"] = {
                "timezone": policy.timezone_name,
                "slots": list(policy.slots),
                "execution_mode": policy.execution_mode.value,
                "missed_slots": policy.missed_slot_policy,
            }
            return self._routing.update_mapping_configuration(
                self._workspace_id, mapping_id, configuration
            )
        except Exception as error:
            raise FolderWorkflowError(
                "Schedule settings are invalid. Use a valid timezone and 24-hour HH:MM times."
            ) from error

    def schedule_preview(self, mapping_id: str, *, count: int = 4):
        if self._slot_planner is None:
            raise FolderWorkflowError("Mapping schedule planning is unavailable.")
        try:
            return self._slot_planner.plan(mapping_id, count=count)
        except Exception as error:
            raise FolderWorkflowError("The mapping schedule could not be resolved.") from error

    def schedule_notice(self, mapping_id: str) -> str:
        if self._slot_planner is None:
            return "Local scheduling is unavailable."
        try:
            return self._slot_planner.policy_for(mapping_id).reliability_label
        except Exception:
            return "The mapping schedule is unavailable."

    def pause(self, mapping_id: str):
        return self._routing.set_mapping_enabled(self._workspace_id, mapping_id, False)

    def resume(self, mapping_id: str):
        return self._routing.set_mapping_enabled(self._workspace_id, mapping_id, True)

    def _eligibility(self, source_file_id: str) -> str:
        # The repository remains the source of truth; this lookup never crosses mappings.
        for mapping in self._routing.list_mappings(self._workspace_id, include_retired=True):
            for source in self._routing.list_source_files(self._workspace_id, mapping.id):
                if source.id == source_file_id:
                    return getattr(source, "eligibility", "pending")
        return "pending"
