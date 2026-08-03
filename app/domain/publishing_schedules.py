"""Pure, deterministic one-time and daily publishing schedule calculations."""
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.publishing import PublishingDomainError

DEFAULT_DAILY_SLOTS = (time(9), time(13), time(17), time(19))


def _zone(name: object) -> ZoneInfo:
    if not isinstance(name, str) or not name.strip(): raise PublishingDomainError("Schedule timezone is required.")
    try: return ZoneInfo(name)
    except ZoneInfoNotFoundError as error: raise PublishingDomainError(f"Unsupported schedule timezone: {name!r}") from error


def _aware(value: object) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise PublishingDomainError("Reference time must be timezone-aware.")
    return value


def _valid_local(day, slot: time, zone: ZoneInfo) -> datetime:
    candidate = datetime.combine(day, slot, tzinfo=zone)
    if candidate.replace(fold=0).utcoffset() != candidate.replace(fold=1).utcoffset():
        raise PublishingDomainError("Schedule slot is ambiguous in its timezone.")
    round_trip = candidate.astimezone(ZoneInfo("UTC")).astimezone(zone)
    if round_trip.replace(tzinfo=None) != candidate.replace(tzinfo=None):
        raise PublishingDomainError("Schedule slot does not exist in its timezone.")
    return candidate


@dataclass(frozen=True)
class DailyPublicationSchedule:
    """An enabled/disabled daily local-time schedule; it executes no work."""
    schedule_id: str
    timezone_name: str
    slots: tuple[time, ...] = DEFAULT_DAILY_SLOTS
    enabled: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.schedule_id, str) or not self.schedule_id.strip(): raise PublishingDomainError("Schedule identifier is required.")
        zone = _zone(self.timezone_name)
        if not isinstance(self.slots, (tuple, list)) or not self.slots or not all(isinstance(slot, time) for slot in self.slots): raise PublishingDomainError("Schedule slots are required.")
        if any(slot.tzinfo is not None for slot in self.slots) or len(set(self.slots)) != len(self.slots): raise PublishingDomainError("Schedule slots must be unique local times.")
        if not isinstance(self.enabled, bool): raise PublishingDomainError("Schedule enabled state must be boolean.")
        object.__setattr__(self, "timezone_name", zone.key)
        object.__setattr__(self, "slots", tuple(sorted(self.slots)))

    def next_run_after(self, reference: datetime) -> datetime | None:
        if not self.enabled: return None
        local = _aware(reference).astimezone(_zone(self.timezone_name))
        for offset in (0, 1):
            day = local.date() + timedelta(days=offset)
            for slot in self.slots:
                candidate = _valid_local(day, slot, local.tzinfo)
                if candidate > local: return candidate
        raise PublishingDomainError("Could not determine the next daily schedule run.")

    def to_dict(self) -> dict[str, object]:
        return {"schedule_id": self.schedule_id, "timezone_name": self.timezone_name, "slots": tuple(slot.isoformat() for slot in self.slots), "enabled": self.enabled}

    @classmethod
    def from_dict(cls, value: object) -> "DailyPublicationSchedule":
        if not isinstance(value, dict) or set(value) != {"schedule_id", "timezone_name", "slots", "enabled"}:
            raise PublishingDomainError("Malformed daily publication schedule.")
        slots = value["slots"]
        if not isinstance(slots, (tuple, list)):
            raise PublishingDomainError("Schedule slots must be a list of canonical local times.")
        parsed = []
        for slot in slots:
            if not isinstance(slot, str) or len(slot) != 8:
                raise PublishingDomainError("Schedule slots must be canonical HH:MM:SS times.")
            try:
                item = time.fromisoformat(slot)
            except ValueError as error:
                raise PublishingDomainError("Schedule slots must be canonical HH:MM:SS times.") from error
            if item.isoformat() != slot or item.tzinfo is not None:
                raise PublishingDomainError("Schedule slots must be canonical HH:MM:SS times.")
            parsed.append(item)
        return cls(value["schedule_id"], value["timezone_name"], tuple(parsed), value["enabled"])
