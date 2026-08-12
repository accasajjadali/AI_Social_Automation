"""Durable, transport-neutral dispatch observability and recovery.

The journal records decisions around a remote attempt but never performs a
network request. Platform adapters remain fail-closed until separately approved.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import Enum
from hashlib import sha256
import json
from pathlib import Path
from threading import RLock
from typing import Callable, Protocol
from urllib.parse import urlparse
from uuid import uuid4

from app.domain.publishing import PublishingPlatform


class DispatchState(str, Enum):
    QUEUED = "queued"
    SUBMITTING = "submitting"
    PUBLISHED = "published"
    FAILED = "failed"
    CANCELLED = "cancelled"
    AMBIGUOUS = "ambiguous"
    DUPLICATE_BLOCKED = "duplicate_blocked"


_TERMINAL = frozenset({
    DispatchState.PUBLISHED,
    DispatchState.FAILED,
    DispatchState.CANCELLED,
    DispatchState.AMBIGUOUS,
    DispatchState.DUPLICATE_BLOCKED,
})
_ALLOWED = {
    DispatchState.QUEUED: frozenset({DispatchState.SUBMITTING, DispatchState.CANCELLED}),
    DispatchState.SUBMITTING: frozenset({
        DispatchState.PUBLISHED,
        DispatchState.FAILED,
        DispatchState.CANCELLED,
        DispatchState.AMBIGUOUS,
    }),
}
_SAFE_URL_SCHEMES = frozenset({"https"})


@dataclass(frozen=True)
class DispatchIdentity:
    source_fingerprint: str
    mapping_id: str
    derivative_hash: str
    account_id: str
    destination_identity: str
    platform: PublishingPlatform
    remote_attempt_identity: str

    def __post_init__(self) -> None:
        for name in (
            "source_fingerprint",
            "mapping_id",
            "derivative_hash",
            "account_id",
            "destination_identity",
            "remote_attempt_identity",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} is required.")
            object.__setattr__(self, name, value.strip())
        object.__setattr__(self, "platform", PublishingPlatform.parse(self.platform))

    @property
    def key(self) -> str:
        payload = "|".join((
            self.source_fingerprint,
            self.mapping_id,
            self.derivative_hash,
            self.account_id,
            self.destination_identity,
            self.platform.value,
            self.remote_attempt_identity,
        ))
        return sha256(payload.encode("utf-8")).hexdigest()

    @property
    def output_key(self) -> str:
        payload = "|".join((
            self.source_fingerprint,
            self.mapping_id,
            self.derivative_hash,
            self.account_id,
            self.destination_identity,
            self.platform.value,
        ))
        return sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class DispatchTransition:
    sequence: int
    state: DispatchState
    occurred_at: str
    code: str
    message: str
    remote_id: str | None = None
    remote_url: str | None = None


@dataclass(frozen=True)
class DispatchRecord:
    id: str
    identity: DispatchIdentity
    transitions: tuple[DispatchTransition, ...]

    @property
    def state(self) -> DispatchState:
        return self.transitions[-1].state

    @property
    def latest(self) -> DispatchTransition:
        return self.transitions[-1]


@dataclass(frozen=True)
class RetryDecision:
    allowed: bool
    message: str


class DispatchJournal(Protocol):
    def list(self) -> tuple[DispatchRecord, ...]: ...
    def save(self, record: DispatchRecord) -> None: ...


class JsonDispatchJournal:
    """Atomic JSON persistence suitable for the desktop's managed data root."""

    def __init__(self, path: Path) -> None:
        self._path = Path(path)
        self._lock = RLock()

    def list(self) -> tuple[DispatchRecord, ...]:
        with self._lock:
            if not self._path.exists():
                return ()
            try:
                payload = json.loads(self._path.read_text(encoding="utf-8"))
                return tuple(_record_from_dict(item) for item in payload)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
                return ()

    def save(self, record: DispatchRecord) -> None:
        with self._lock:
            records = {item.id: item for item in self.list()}
            previous = records.get(record.id)
            if previous is not None:
                if record.transitions[: len(previous.transitions)] != previous.transitions:
                    raise ValueError("Dispatch history is immutable.")
                if len(record.transitions) != len(previous.transitions) + 1:
                    raise ValueError("Exactly one dispatch transition must be appended.")
            records[record.id] = record
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(self._path.suffix + ".tmp")
            temporary.write_text(
                json.dumps([_record_to_dict(item) for item in sorted(records.values(), key=lambda value: value.id)], indent=2),
                encoding="utf-8",
            )
            temporary.replace(self._path)


class DispatchObservabilityService:
    def __init__(self, journal: DispatchJournal, *, clock: Callable[[], datetime] | None = None) -> None:
        self._journal = journal
        self._clock = clock or (lambda: datetime.now(UTC))
        self._lock = RLock()

    def records(self) -> tuple[DispatchRecord, ...]:
        return tuple(sorted(self._journal.list(), key=lambda item: item.latest.occurred_at, reverse=True))

    def begin(self, identity: DispatchIdentity) -> DispatchRecord:
        with self._lock:
            records = self._journal.list()
            exact = next((item for item in records if item.identity.key == identity.key), None)
            if exact is not None:
                return exact
            same_output = next(
                (
                    item
                    for item in reversed(records)
                    if item.identity.output_key == identity.output_key
                    and item.state in {
                        DispatchState.QUEUED,
                        DispatchState.SUBMITTING,
                        DispatchState.PUBLISHED,
                        DispatchState.AMBIGUOUS,
                    }
                ),
                None,
            )
            if same_output is not None:
                return self._create(
                    identity,
                    DispatchState.DUPLICATE_BLOCKED,
                    "duplicate_blocked",
                    "A matching output already has an active, published, or ambiguous remote attempt.",
                )
            return self._create(identity, DispatchState.QUEUED, "queued", "Dispatch intent recorded; no remote request has started.")

    def mark_submitting(self, record_id: str) -> DispatchRecord:
        return self._append(record_id, DispatchState.SUBMITTING, "submitting", "The approved adapter began one remote attempt.")

    def mark_published(
        self,
        record_id: str,
        *,
        remote_id: str,
        remote_url: str | None = None,
    ) -> DispatchRecord:
        remote_id = _safe_remote_id(remote_id)
        remote_url = _safe_remote_url(remote_url)
        return self._append(
            record_id,
            DispatchState.PUBLISHED,
            "published",
            "The platform confirmed the remote item.",
            remote_id=remote_id,
            remote_url=remote_url,
        )

    def mark_failed(self, record_id: str, code: str = "remote_failed") -> DispatchRecord:
        return self._append(record_id, DispatchState.FAILED, _safe_code(code), "The remote attempt failed before confirmation.")

    def mark_cancelled(self, record_id: str) -> DispatchRecord:
        return self._append(record_id, DispatchState.CANCELLED, "cancelled", "The remote attempt was cancelled.")

    def mark_ambiguous(self, record_id: str, code: str = "remote_state_unknown") -> DispatchRecord:
        return self._append(
            record_id,
            DispatchState.AMBIGUOUS,
            _safe_code(code),
            "Remote completion is unknown. Inspect the exact destination account before any manual recovery.",
        )

    def apply_callback(
        self,
        record_id: str,
        *,
        remote_attempt_identity: str,
        state: DispatchState,
        remote_id: str | None = None,
        remote_url: str | None = None,
    ) -> DispatchRecord:
        record = self._find(record_id)
        if record.identity.remote_attempt_identity != remote_attempt_identity.strip():
            if record.state is DispatchState.SUBMITTING:
                return self.mark_ambiguous(record_id, "callback_identity_mismatch")
            return record
        if record.state is state:
            return record
        if record.state in _TERMINAL:
            return record
        if state is DispatchState.PUBLISHED:
            return self.mark_published(record_id, remote_id=remote_id or "", remote_url=remote_url)
        if state is DispatchState.FAILED:
            return self.mark_failed(record_id, "callback_failed")
        if state is DispatchState.CANCELLED:
            return self.mark_cancelled(record_id)
        if state is DispatchState.AMBIGUOUS:
            return self.mark_ambiguous(record_id)
        raise ValueError("The callback state is not a terminal dispatch result.")

    def retry_decision(self, record_id: str) -> RetryDecision:
        state = self._find(record_id).state
        if state in {DispatchState.FAILED, DispatchState.CANCELLED}:
            return RetryDecision(True, "A new explicitly confirmed remote attempt may be created.")
        if state is DispatchState.AMBIGUOUS:
            return RetryDecision(False, "Inspect the exact destination account; automatic retry is blocked.")
        if state is DispatchState.PUBLISHED:
            return RetryDecision(False, "The output is already published; retry would risk a duplicate.")
        if state is DispatchState.DUPLICATE_BLOCKED:
            return RetryDecision(False, "Review the existing matching attempt before taking action.")
        return RetryDecision(False, "Wait for the current remote attempt to reach a known terminal state.")

    def _create(self, identity: DispatchIdentity, state: DispatchState, code: str, message: str) -> DispatchRecord:
        record = DispatchRecord(uuid4().hex, identity, (self._transition(1, state, code, message),))
        self._journal.save(record)
        return record

    def _append(
        self,
        record_id: str,
        state: DispatchState,
        code: str,
        message: str,
        *,
        remote_id: str | None = None,
        remote_url: str | None = None,
    ) -> DispatchRecord:
        with self._lock:
            record = self._find(record_id)
            if record.state is state:
                return record
            if state not in _ALLOWED.get(record.state, frozenset()):
                raise ValueError("The dispatch state transition is not allowed.")
            updated = DispatchRecord(
                record.id,
                record.identity,
                record.transitions
                + (self._transition(len(record.transitions) + 1, state, code, message, remote_id, remote_url),),
            )
            self._journal.save(updated)
            return updated

    def _find(self, record_id: str) -> DispatchRecord:
        record = next((item for item in self._journal.list() if item.id == record_id), None)
        if record is None:
            raise ValueError("The dispatch attempt is unavailable.")
        return record

    def _transition(
        self,
        sequence: int,
        state: DispatchState,
        code: str,
        message: str,
        remote_id: str | None = None,
        remote_url: str | None = None,
    ) -> DispatchTransition:
        return DispatchTransition(sequence, state, self._clock().astimezone(UTC).isoformat(), code, message, remote_id, remote_url)


def _safe_code(value: str) -> str:
    cleaned = "".join(character for character in value.strip().lower() if character.isalnum() or character == "_")
    return cleaned[:64] or "remote_failed"


def _safe_remote_id(value: str) -> str:
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 200 or any(character.isspace() for character in cleaned):
        raise ValueError("A safe remote identifier is required.")
    return cleaned


def _safe_remote_url(value: str | None) -> str | None:
    if value is None:
        return None
    parsed = urlparse(value.strip())
    if parsed.scheme not in _SAFE_URL_SCHEMES or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("The remote URL is not safe to display.")
    return value.strip()


def _record_to_dict(record: DispatchRecord) -> dict:
    return {
        "id": record.id,
        "identity": {
            **asdict(record.identity),
            "platform": record.identity.platform.value,
        },
        "transitions": [
            {
                **asdict(transition),
                "state": transition.state.value,
            }
            for transition in record.transitions
        ],
    }


def _record_from_dict(payload: dict) -> DispatchRecord:
    identity_payload = dict(payload["identity"])
    identity_payload["platform"] = PublishingPlatform.parse(identity_payload["platform"])
    return DispatchRecord(
        str(payload["id"]),
        DispatchIdentity(**identity_payload),
        tuple(
            DispatchTransition(
                int(item["sequence"]),
                DispatchState(item["state"]),
                str(item["occurred_at"]),
                str(item["code"]),
                str(item["message"]),
                item.get("remote_id"),
                item.get("remote_url"),
            )
            for item in payload["transitions"]
        ),
    )
