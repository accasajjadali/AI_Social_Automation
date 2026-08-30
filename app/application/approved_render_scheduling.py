"""Bind one current approved local render to one durable recurring desktop slot."""
from __future__ import annotations

from datetime import UTC
from hashlib import sha256

from app.scheduler.folder_slots import ScheduleExecutionMode


class ApprovedRenderSchedulingError(ValueError):
    """Sanitized local scheduling failure."""


class ApprovedRenderSchedulingService:
    """Create durable local schedule intent without queueing or remote dispatch."""

    def __init__(self, *, workspace_id, routing, renderer, planner, scheduler):
        self.workspace_id = workspace_id
        self.routing = routing
        self.renderer = renderer
        self.planner = planner
        self.scheduler = scheduler

    def status(self, mapping_id: str, source_file_id: str):
        render = self.renderer.current_completed(
            self.workspace_id, mapping_id, source_file_id
        )
        if render is None:
            return None
        existing = self.scheduler.repository.find_identity(
            self.workspace_id, self._publication_id(render.id)
        )
        if existing is not None and existing.state in {"cancelled", "failed"}:
            return None
        return existing

    def schedule(self, mapping_id: str, source_file_id: str):
        mapping = self.routing.get_mapping(self.workspace_id, mapping_id)
        if mapping is None or not mapping.enabled:
            raise ApprovedRenderSchedulingError(
                "The selected folder mapping is unavailable or paused."
            )
        policy = self.planner.policy_for(mapping_id)
        cloud_tiktok = (
            mapping.platform.value == "tiktok"
            and policy.execution_mode is ScheduleExecutionMode.PLATFORM_NATIVE
        )
        if policy.execution_mode is not ScheduleExecutionMode.LOCAL_DESKTOP and not cloud_tiktok:
            raise ApprovedRenderSchedulingError(
                "Only verified local-desktop scheduling or TikTok cloud scheduling is available."
            )
        render = self.renderer.current_completed(
            self.workspace_id, mapping_id, source_file_id
        )
        if render is None:
            raise ApprovedRenderSchedulingError(
                "Render the current approved video before scheduling it."
            )
        publication_id = self._publication_id(render.id)
        existing = self.scheduler.repository.find_identity(
            self.workspace_id, publication_id
        )
        if existing is not None and existing.state not in {"cancelled", "failed"}:
            return existing

        prefix = self._mapping_prefix(mapping_id)
        occupied = {
            self._utc(item.due_at)
            for item in self.scheduler.repository.list(self.workspace_id)
            if item.id.startswith(prefix) and item.state not in {"cancelled", "failed"}
        }
        slot = next(
            (
                item
                for item in self.planner.plan(mapping_id, count=100)
                if item.due_at_utc not in occupied
            ),
            None,
        )
        if slot is None:
            raise ApprovedRenderSchedulingError(
                "No available recurring slot could be assigned."
            )
        if existing is not None:
            existing.due_at = slot.due_at_utc
            existing.timezone_name = policy.timezone_name
            existing.state = "pending"
            existing.claim_token = None
            existing.claimed_at = None
            existing.dispatched_at = None
            existing.completed_at = None
            existing.cancelled_at = None
            existing.failed_at = None
            existing.safe_error_code = None
            return self.scheduler.repository.save(existing)

        schedule_id = f"{prefix}{render.id[:32]}"
        return self.scheduler.create(
            schedule_id,
            publication_id,
            slot.local_time,
            policy.timezone_name,
        )

    @staticmethod
    def _publication_id(render_id: str) -> str:
        return f"folder-render-{render_id}"

    @staticmethod
    def _mapping_prefix(mapping_id: str) -> str:
        digest = sha256(mapping_id.encode("utf-8")).hexdigest()[:12]
        return f"folder-{digest}-"

    @staticmethod
    def _utc(value):
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
