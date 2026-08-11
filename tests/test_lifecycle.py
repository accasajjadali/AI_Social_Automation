import pytest
from app.core.lifecycle import LifecycleState, validate_transition


def test_lifecycle_accepts_phase_two_paths():
    validate_transition(LifecycleState.READY, LifecycleState.SCHEDULED)
    validate_transition(LifecycleState.SCHEDULED, LifecycleState.POSTED)
    validate_transition(LifecycleState.READY, LifecycleState.FAILED)
    validate_transition(LifecycleState.SCHEDULED, LifecycleState.FAILED)
    validate_transition(LifecycleState.FAILED, LifecycleState.READY)


def test_lifecycle_rejects_skipped_state():
    with pytest.raises(ValueError):
        validate_transition(LifecycleState.READY, LifecycleState.POSTED)
