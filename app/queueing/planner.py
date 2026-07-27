"""Creates queue plans only; no worker or scheduler execution is implemented."""
from datetime import datetime
from app.core.lifecycle import LifecycleState, validate_transition
from app.domain.models import ContentAsset, SchedulePlan


class QueuePlanner:
    def plan(self, asset: ContentAsset, platform: str, when: datetime) -> SchedulePlan:
        validate_transition(asset.state, LifecycleState.SCHEDULED)
        if when.tzinfo is None:
            raise ValueError("Schedule time must include a UTC offset.")
        return SchedulePlan(asset_id=asset.id, platform=platform, scheduled_for=when)
