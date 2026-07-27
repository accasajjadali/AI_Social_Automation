from datetime import datetime, timezone
from pydantic import BaseModel, Field
from app.core.lifecycle import LifecycleState


class ContentAsset(BaseModel):
    id: str
    workspace_id: str | None = None
    project_id: str | None = None
    ready_path: str
    sha256: str = Field(min_length=64, max_length=64)
    media_type: str
    state: LifecycleState = LifecycleState.READY
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SchedulePlan(BaseModel):
    asset_id: str
    platform: str
    scheduled_for: datetime
    state: LifecycleState = LifecycleState.SCHEDULED
