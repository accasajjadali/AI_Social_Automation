from datetime import UTC, datetime, time
import pytest
from app.domain.publishing import PublishingDomainError
from app.domain.publishing_schedules import DailyPublicationSchedule, DEFAULT_DAILY_SLOTS

def test_default_slots_and_deterministic_next_run():
    schedule=DailyPublicationSchedule("schedule-1", "America/Los_Angeles")
    assert schedule.slots == DEFAULT_DAILY_SLOTS
    assert schedule.next_run_after(datetime(2026,1,1,16,tzinfo=UTC)).isoformat() == "2026-01-01T09:00:00-08:00"

def test_disabled_schedule_has_no_next_run():
    assert DailyPublicationSchedule("schedule-1","UTC",enabled=False).next_run_after(datetime(2026,1,1,tzinfo=UTC)) is None

def test_slots_are_sorted_and_require_aware_reference():
    schedule=DailyPublicationSchedule("schedule-1","UTC",(time(17),time(9)))
    assert schedule.slots == (time(9),time(17))
    with pytest.raises(PublishingDomainError, match="timezone-aware"): schedule.next_run_after(datetime(2026,1,1))

def test_invalid_zone_and_dst_ambiguity_are_rejected():
    with pytest.raises(PublishingDomainError, match="Unsupported"): DailyPublicationSchedule("id","No/Such_Zone")
    schedule=DailyPublicationSchedule("id","America/Los_Angeles",(time(1,30),))
    with pytest.raises(PublishingDomainError, match="ambiguous"): schedule.next_run_after(datetime(2026,11,1,tzinfo=UTC))


def test_strict_serialization_round_trips_without_local_clock_or_timezone_loss():
    schedule=DailyPublicationSchedule("schedule-1","America/New_York",(time(19),time(9)),False)
    data=schedule.to_dict()
    assert data == {"schedule_id":"schedule-1","timezone_name":"America/New_York","slots":("09:00:00","19:00:00"),"enabled":False}
    assert DailyPublicationSchedule.from_dict(data) == schedule


@pytest.mark.parametrize("value", [
    {}, {"schedule_id":"id","timezone_name":"UTC","slots":(),"enabled":True,"unknown":1},
    {"schedule_id":"id","timezone_name":"UTC","slots":("09:00",),"enabled":True},
    {"schedule_id":"id","timezone_name":"UTC","slots":("09:00:00",),"enabled":"true"},
])
def test_strict_serialization_rejects_missing_unknown_and_noncanonical_values(value):
    with pytest.raises(PublishingDomainError): DailyPublicationSchedule.from_dict(value)
