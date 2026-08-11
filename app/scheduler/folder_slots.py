"""Deterministic, mapping-scoped publishing slot planning.

Planning creates no queue item and performs no remote operation.  It only
calculates truthful future intent from the immutable configuration attached to
one explicit folder/account mapping.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.application.folder_routing import FolderRoutingError


DEFAULT_PUBLISHING_SLOTS = ("09:00", "13:00", "17:00", "19:00")


class ScheduleExecutionMode(StrEnum):
    LOCAL_DESKTOP = "local_desktop"
    PLATFORM_NATIVE = "platform_native"


@dataclass(frozen=True)
class MappingSchedulePolicy:
    timezone_name: str = "UTC"
    slots: tuple[str, ...] = DEFAULT_PUBLISHING_SLOTS
    execution_mode: ScheduleExecutionMode = ScheduleExecutionMode.LOCAL_DESKTOP
    missed_slot_policy: str = "skip"

    def __post_init__(self) -> None:
        try:
            ZoneInfo(self.timezone_name)
        except (TypeError, ZoneInfoNotFoundError) as error:
            raise FolderRoutingError("The mapping schedule timezone is unavailable.") from error
        normalized = tuple(sorted({_normalize_slot(value) for value in self.slots}))
        if not normalized:
            raise FolderRoutingError("At least one publishing slot is required.")
        object.__setattr__(self, "slots", normalized)
        object.__setattr__(self, "execution_mode", ScheduleExecutionMode(self.execution_mode))
        if self.missed_slot_policy not in {"skip", "next_available"}:
            raise FolderRoutingError("The missed-slot policy is invalid.")

    @property
    def reliability_label(self) -> str:
        if self.execution_mode is ScheduleExecutionMode.PLATFORM_NATIVE:
            return "Platform-native scheduling requires a verified, approved platform capability."
        return "Local schedule — the desktop application and laptop must be running."


@dataclass(frozen=True)
class PlannedPublishingSlot:
    mapping_id: str
    account_id: str
    destination_identity: str
    platform: str
    sequence: int
    local_time: datetime
    due_at_utc: datetime
    execution_mode: ScheduleExecutionMode
    reliability_label: str


class MappingSlotPlanner:
    """Resolve independent future slots for one exact folder/account mapping."""

    def __init__(
        self,
        routing,
        workspace_id: str,
        *,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._routing = routing
        self._workspace_id = workspace_id
        self._now = now or (lambda: datetime.now(UTC))

    def policy_for(self, mapping_id: str) -> MappingSchedulePolicy:
        mapping = self._mapping(mapping_id)
        return policy_from_configuration(mapping.configuration)

    def plan(
        self,
        mapping_id: str,
        *,
        count: int = 4,
        after: datetime | None = None,
    ) -> tuple[PlannedPublishingSlot, ...]:
        if isinstance(count, bool) or not isinstance(count, int) or count < 1 or count > 100:
            raise FolderRoutingError("Schedule preview count must be between 1 and 100.")
        mapping = self._mapping(mapping_id)
        if not mapping.enabled:
            raise FolderRoutingError("This folder mapping is paused.")
        policy = policy_from_configuration(mapping.configuration)
        threshold = after or self._now()
        if threshold.tzinfo is None:
            raise FolderRoutingError("Schedule planning requires an offset-aware clock.")
        zone = ZoneInfo(policy.timezone_name)
        local_threshold = threshold.astimezone(zone)
        results: list[PlannedPublishingSlot] = []
        day = local_threshold.date()
        # The upper bound prevents malformed configuration or timezone behavior
        # from turning planning into unbounded polling.
        for offset in range(370):
            candidate_day = day + timedelta(days=offset)
            for slot in policy.slots:
                local_candidate = _resolve_local(candidate_day, _slot_time(slot), zone)
                if local_candidate is None or local_candidate <= local_threshold:
                    continue
                results.append(
                    PlannedPublishingSlot(
                        mapping_id=mapping.id,
                        account_id=mapping.account_id,
                        destination_identity=mapping.destination_identity,
                        platform=mapping.platform.value,
                        sequence=len(results) + 1,
                        local_time=local_candidate,
                        due_at_utc=local_candidate.astimezone(UTC),
                        execution_mode=policy.execution_mode,
                        reliability_label=policy.reliability_label,
                    )
                )
                if len(results) == count:
                    return tuple(results)
        raise FolderRoutingError("Future publishing slots could not be resolved.")

    def _mapping(self, mapping_id: str):
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        if mapping is None:
            raise FolderRoutingError("The selected folder mapping is unavailable.")
        return mapping


def policy_from_configuration(configuration: Mapping[str, object]) -> MappingSchedulePolicy:
    """Decode secret-free mapping configuration with backwards compatibility."""

    nested = configuration.get("schedule_policy", {})
    values = nested if isinstance(nested, Mapping) else {}
    timezone_name = values.get("timezone", configuration.get("schedule_timezone", "UTC"))
    slots = values.get("slots", configuration.get("schedule_slots", DEFAULT_PUBLISHING_SLOTS))
    execution_mode = values.get("execution_mode", configuration.get("schedule_mode", ScheduleExecutionMode.LOCAL_DESKTOP))
    missed_slot_policy = values.get("missed_slots", configuration.get("missed_slot_policy", "skip"))
    if not isinstance(timezone_name, str):
        raise FolderRoutingError("The mapping schedule timezone is invalid.")
    if isinstance(slots, str) or not isinstance(slots, Sequence):
        raise FolderRoutingError("Mapping schedule slots must be a list.")
    if not isinstance(execution_mode, str):
        raise FolderRoutingError("The mapping schedule execution mode is invalid.")
    if not isinstance(missed_slot_policy, str):
        raise FolderRoutingError("The missed-slot policy is invalid.")
    return MappingSchedulePolicy(
        timezone_name=timezone_name,
        slots=tuple(slots),
        execution_mode=ScheduleExecutionMode(execution_mode),
        missed_slot_policy=missed_slot_policy,
    )


def _normalize_slot(value: object) -> str:
    if not isinstance(value, str):
        raise FolderRoutingError("Publishing slots must use HH:MM text.")
    try:
        parsed = datetime.strptime(value.strip(), "%H:%M").time()
    except ValueError as error:
        raise FolderRoutingError("Publishing slots must use 24-hour HH:MM format.") from error
    return f"{parsed.hour:02d}:{parsed.minute:02d}"


def _slot_time(value: str) -> time:
    hour, minute = (int(part) for part in value.split(":"))
    return time(hour, minute)


def _resolve_local(day: date, slot: time, zone: ZoneInfo) -> datetime | None:
    """Return the earliest real instant for a wall time, or skip a DST gap."""

    naive = datetime.combine(day, slot)
    candidates: list[datetime] = []
    for fold in (0, 1):
        candidate = naive.replace(tzinfo=zone, fold=fold)
        round_trip = candidate.astimezone(UTC).astimezone(zone)
        if round_trip.replace(tzinfo=None) == naive and round_trip.fold == fold:
            candidates.append(candidate)
    if not candidates:
        return None
    return min(candidates, key=lambda item: item.astimezone(UTC))
