"""Schedule-request validation only. Execution is intentionally out of scope."""
from datetime import datetime


def validate_schedule_request(when: datetime, now: datetime) -> None:
    if when.tzinfo is None:
        raise ValueError("Schedule time must include a UTC offset.")
    if when <= now:
        raise ValueError("Schedule time must be in the future.")
