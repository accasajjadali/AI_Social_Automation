"""Typed, secret-free records for the Folder-to-Publish routing foundation."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import json
from typing import Mapping

from app.domain.publishing import PublishingPlatform


class FolderRoutingError(ValueError):
    """A folder-routing value or transition is invalid."""


class MappingFileState(StrEnum):
    DISCOVERED = "discovered"
    QUEUED = "queued"
    PROCESSING = "processing"
    RENDERED = "rendered"
    SCHEDULED = "scheduled"
    PUBLISHED = "published"
    FAILED = "failed"
    SKIPPED = "skipped"
    DUPLICATE = "duplicate"


class AutomationRunState(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


_UNSAFE_CONFIGURATION_KEYS = frozenset({"api_key", "credential", "credentials", "password", "refresh_token", "secret", "token"})


def _required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FolderRoutingError(f"{field_name} is required.")
    return value.strip()


def _validate_configuration_value(value: object) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            if not isinstance(key, str) or key.casefold() in _UNSAFE_CONFIGURATION_KEYS:
                raise FolderRoutingError("Mapping configuration contains an unsafe field.")
            _validate_configuration_value(nested)
    elif isinstance(value, (list, tuple)):
        for nested in value:
            _validate_configuration_value(nested)
    elif not isinstance(value, (str, int, float, bool, type(None))):
        raise FolderRoutingError("Mapping configuration contains an unsupported value.")


def _safe_configuration(value: Mapping[str, object] | None) -> str:
    if value is None:
        return "{}"
    if not isinstance(value, Mapping):
        raise FolderRoutingError("Mapping configuration must be an object.")
    _validate_configuration_value(value)
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise FolderRoutingError("Mapping configuration is not serializable.") from error


def decode_configuration(value: str) -> dict[str, object]:
    try:
        decoded = json.loads(value)
    except (TypeError, ValueError) as error:
        raise FolderRoutingError("Stored mapping configuration is invalid.") from error
    _safe_configuration(decoded)
    return decoded


@dataclass(frozen=True)
class SourceFolder:
    id: str
    workspace_id: str
    canonical_path: str
    label: str
    is_active: bool = True

    def __post_init__(self) -> None:
        for name in ("id", "workspace_id", "canonical_path", "label"):
            object.__setattr__(self, name, _required(getattr(self, name), name))
        if not isinstance(self.is_active, bool):
            raise FolderRoutingError("is_active must be boolean.")


@dataclass(frozen=True)
class FolderAccountMapping:
    id: str
    workspace_id: str
    source_folder_id: str
    account_id: str
    platform: PublishingPlatform
    destination_identity: str
    channel_profile_id: str | None = None
    configuration: Mapping[str, object] = field(default_factory=dict)
    enabled: bool = True

    def __post_init__(self) -> None:
        for name in ("id", "workspace_id", "source_folder_id", "account_id", "destination_identity"):
            object.__setattr__(self, name, _required(getattr(self, name), name))
        object.__setattr__(self, "platform", PublishingPlatform.parse(self.platform))
        if self.channel_profile_id is not None:
            object.__setattr__(self, "channel_profile_id", _required(self.channel_profile_id, "channel_profile_id"))
        if not isinstance(self.enabled, bool):
            raise FolderRoutingError("enabled must be boolean.")
        object.__setattr__(self, "configuration", decode_configuration(_safe_configuration(self.configuration)))

    def configuration_json(self) -> str:
        return _safe_configuration(self.configuration)


@dataclass(frozen=True)
class MappingSourceFile:
    id: str
    workspace_id: str
    mapping_id: str
    source_fingerprint: str
    source_path: str
    state: MappingFileState = MappingFileState.DISCOVERED
    remote_post_id: str | None = None
    safe_error_code: str | None = None

    def __post_init__(self) -> None:
        for name in ("id", "workspace_id", "mapping_id", "source_fingerprint", "source_path"):
            object.__setattr__(self, name, _required(getattr(self, name), name))
        object.__setattr__(self, "state", MappingFileState(self.state))
        if self.remote_post_id is not None:
            object.__setattr__(self, "remote_post_id", _required(self.remote_post_id, "remote_post_id"))
        if self.safe_error_code is not None:
            object.__setattr__(self, "safe_error_code", _required(self.safe_error_code, "safe_error_code"))


@dataclass(frozen=True)
class FolderAutomationRun:
    id: str
    workspace_id: str
    mapping_id: str
    state: AutomationRunState = AutomationRunState.CREATED
    safe_error_code: str | None = None

    def __post_init__(self) -> None:
        for name in ("id", "workspace_id", "mapping_id"):
            object.__setattr__(self, name, _required(getattr(self, name), name))
        object.__setattr__(self, "state", AutomationRunState(self.state))
        if self.safe_error_code is not None:
            object.__setattr__(self, "safe_error_code", _required(self.safe_error_code, "safe_error_code"))


@dataclass(frozen=True)
class DerivedFolderOutput:
    id: str
    workspace_id: str
    mapping_id: str
    source_file_id: str
    output_path: str
    output_hash: str
    state: str = "planned"

    def __post_init__(self) -> None:
        for name in ("id", "workspace_id", "mapping_id", "source_file_id", "output_path", "output_hash", "state"):
            object.__setattr__(self, name, _required(getattr(self, name), name))


def transition_allowed(current: MappingFileState, next_state: MappingFileState) -> bool:
    """Conservative mapping-local state machine; terminal history is preserved."""
    allowed = {
        MappingFileState.DISCOVERED: {MappingFileState.QUEUED, MappingFileState.SKIPPED, MappingFileState.DUPLICATE},
        MappingFileState.QUEUED: {MappingFileState.PROCESSING, MappingFileState.SKIPPED, MappingFileState.FAILED},
        MappingFileState.PROCESSING: {MappingFileState.RENDERED, MappingFileState.FAILED},
        MappingFileState.RENDERED: {MappingFileState.SCHEDULED, MappingFileState.FAILED},
        MappingFileState.SCHEDULED: {MappingFileState.PUBLISHED, MappingFileState.FAILED},
        MappingFileState.FAILED: {MappingFileState.QUEUED, MappingFileState.SKIPPED},
        MappingFileState.SKIPPED: set(),
        MappingFileState.DUPLICATE: set(),
        MappingFileState.PUBLISHED: set(),
    }
    return next_state in allowed[current]
