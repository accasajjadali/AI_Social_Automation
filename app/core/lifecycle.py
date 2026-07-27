"""Lifecycle state machine shared by pipeline and queue planning."""
from enum import StrEnum


class LifecycleState(StrEnum):
    READY = "READY"
    SCHEDULED = "SCHEDULED"
    POSTED = "POSTED"
    FAILED = "FAILED"


_ALLOWED = {
    LifecycleState.READY: {LifecycleState.SCHEDULED, LifecycleState.FAILED},
    LifecycleState.SCHEDULED: {LifecycleState.POSTED, LifecycleState.FAILED},
    LifecycleState.POSTED: set(),
    LifecycleState.FAILED: {LifecycleState.READY},
}


def validate_transition(current: LifecycleState, target: LifecycleState) -> None:
    if target not in _ALLOWED[current]:
        raise ValueError(f"Invalid lifecycle transition: {current} -> {target}")
