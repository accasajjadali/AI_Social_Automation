"""Validated, local-first desktop application settings.

This module deliberately keeps settings independent from Qt, SQLAlchemy, and
external executables.  Executable availability is checked through an injected
probe so normal application construction and unit tests never launch ffmpeg.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import json
import os
from pathlib import Path
import tempfile
from typing import Callable

from app.domain.editing.exports import PRESETS, OverwritePolicy


SETTINGS_SCHEMA_VERSION = 1
MIN_RENDER_CONCURRENCY = 1
MAX_RENDER_CONCURRENCY = 8


class ApplicationSettingsError(ValueError):
    """Base error for settings that cannot be safely used."""


class SettingsValidationError(ApplicationSettingsError):
    """A settings value is structurally invalid."""


class SettingsPersistenceError(ApplicationSettingsError):
    """Settings could not be read or atomically persisted."""


def _path_value(value: Path | str, field: str) -> Path:
    if not isinstance(value, (Path, str)):
        raise SettingsValidationError(f"{field} must be a path.")
    if not str(value).strip():
        raise SettingsValidationError(f"{field} is required.")
    return Path(value)


def _executable_value(value: Path | str | None, field: str) -> Path | None:
    if value is None:
        return None
    return _path_value(value, field)


@dataclass(frozen=True)
class ApplicationSettings:
    """The complete, portable desktop settings value object."""

    ffmpeg_executable: Path | None = None
    ffprobe_executable: Path | None = None
    default_export_directory: Path = Path("exports")
    temporary_directory: Path = Path("temp")
    overwrite_policy: OverwritePolicy = OverwritePolicy.FAIL
    default_export_profile: str = "youtube_landscape"
    render_concurrency: int = MIN_RENDER_CONCURRENCY
    schema_version: int = SETTINGS_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "ffmpeg_executable", _executable_value(self.ffmpeg_executable, "FFmpeg executable"))
        object.__setattr__(self, "ffprobe_executable", _executable_value(self.ffprobe_executable, "FFprobe executable"))
        object.__setattr__(self, "default_export_directory", _path_value(self.default_export_directory, "Default export directory"))
        object.__setattr__(self, "temporary_directory", _path_value(self.temporary_directory, "Temporary directory"))
        try:
            object.__setattr__(self, "overwrite_policy", OverwritePolicy(self.overwrite_policy))
        except (TypeError, ValueError) as error:
            raise SettingsValidationError("Unsupported overwrite policy.") from error
        if not isinstance(self.default_export_profile, str) or self.default_export_profile not in PRESETS:
            raise SettingsValidationError("Unsupported default export profile.")
        if isinstance(self.render_concurrency, bool) or not isinstance(self.render_concurrency, int):
            raise SettingsValidationError("Render concurrency must be an integer.")
        if not MIN_RENDER_CONCURRENCY <= self.render_concurrency <= MAX_RENDER_CONCURRENCY:
            raise SettingsValidationError(
                f"Render concurrency must be between {MIN_RENDER_CONCURRENCY} and {MAX_RENDER_CONCURRENCY}."
            )
        if self.schema_version != SETTINGS_SCHEMA_VERSION:
            raise SettingsValidationError("Unsupported settings schema version.")


def validate_settings(
    settings: ApplicationSettings,
    executable_probe: Callable[[Path], bool] | None = None,
) -> ApplicationSettings:
    """Return a verified immutable settings value without touching global state."""
    if not isinstance(settings, ApplicationSettings):
        raise SettingsValidationError("Application settings are required.")
    if executable_probe is not None:
        for label, executable in (("FFmpeg", settings.ffmpeg_executable), ("FFprobe", settings.ffprobe_executable)):
            if executable is not None and not executable_probe(executable):
                raise SettingsValidationError(f"{label} executable is unavailable: {executable}")
    return settings


def _serialize(settings: ApplicationSettings) -> dict[str, object]:
    return {
        "default_export_directory": str(settings.default_export_directory),
        "default_export_profile": settings.default_export_profile,
        "ffmpeg_executable": None if settings.ffmpeg_executable is None else str(settings.ffmpeg_executable),
        "ffprobe_executable": None if settings.ffprobe_executable is None else str(settings.ffprobe_executable),
        "overwrite_policy": settings.overwrite_policy.value,
        "render_concurrency": settings.render_concurrency,
        "schema_version": settings.schema_version,
        "temporary_directory": str(settings.temporary_directory),
    }


def _deserialize(value: object) -> ApplicationSettings:
    if not isinstance(value, dict):
        raise SettingsPersistenceError("Settings file must contain one JSON object.")
    expected = set(_serialize(ApplicationSettings()))
    if set(value) != expected:
        raise SettingsPersistenceError("Settings file has unsupported or missing fields.")
    try:
        return ApplicationSettings(**value)
    except (TypeError, ValueError) as error:
        raise SettingsPersistenceError(f"Settings file is invalid: {error}") from error


class LocalApplicationSettingsRepository:
    """Atomic JSON persistence for one local application settings document."""

    def __init__(self, path: Path | str) -> None:
        self.path = _path_value(path, "Settings file")

    def load(self) -> ApplicationSettings:
        if not self.path.exists():
            return ApplicationSettings()
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                return _deserialize(json.load(handle))
        except SettingsPersistenceError:
            raise
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as error:
            raise SettingsPersistenceError(f"Could not load settings from {self.path}: {error}") from error

    def save(self, settings: ApplicationSettings) -> ApplicationSettings:
        settings = validate_settings(settings)
        parent = self.path.parent
        temporary_path: Path | None = None
        try:
            parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=parent, prefix=f".{self.path.name}.", suffix=".tmp", delete=False
            ) as handle:
                temporary_path = Path(handle.name)
                json.dump(_serialize(settings), handle, sort_keys=True, separators=(",", ":"))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, self.path)
            return settings
        except OSError as error:
            raise SettingsPersistenceError(f"Could not save settings to {self.path}: {error}") from error
        finally:
            if temporary_path is not None and temporary_path.exists():
                try:
                    temporary_path.unlink()
                except OSError:
                    pass


@dataclass(frozen=True)
class SettingsPresentationState:
    """Presentation-ready immutable settings state."""
    settings: ApplicationSettings
    draft: ApplicationSettings | None = None
    has_unsaved_changes: bool = False
    can_save: bool = False
    can_reset: bool = True
    chooser_enabled: bool = True
    message: str = ""

    def __post_init__(self):
        if self.draft is None:
            object.__setattr__(self, "draft", self.settings)


class ApplicationSettingsController:
    """Qt-free validation, durable saving, and post-save propagation."""
    _CHOOSABLE_FIELDS = frozenset(("ffmpeg_executable", "ffprobe_executable", "default_export_directory", "temporary_directory"))

    def __init__(self, repository, *, executable_probe=None, propagators=(), observers=()):
        self.repository = repository
        self.executable_probe = executable_probe
        self.propagators = tuple(propagators)
        self.observers = tuple(observers)
        self._settings = None
        self._draft = None

    @property
    def settings(self):
        return self._settings

    def _state(self, message=""):
        settings = self._settings or ApplicationSettings()
        draft = self._draft or settings
        return SettingsPresentationState(settings, draft, draft != settings, draft != settings, message=message)

    def _publish(self, state):
        for observer in self.observers:
            observer(state)
        return state

    def load(self):
        try:
            self._settings = self.repository.load()
            self._draft = self._settings
            return self._state()
        except SettingsPersistenceError as error:
            return self._state(f"Could not load settings: {error}")

    def edit(self, **changes):
        if not set(changes).issubset(set(ApplicationSettings.__dataclass_fields__) - {"schema_version"}):
            return self._state("Could not update settings: unsupported setting.")
        try:
            self._draft = replace(self._draft or self._settings or ApplicationSettings(), **changes)
        except (ApplicationSettingsError, TypeError, ValueError) as error:
            return self._state(f"Could not update settings: {error}")
        return self._state()

    def choose(self, field, provider):
        if field not in self._CHOOSABLE_FIELDS:
            return self._state("Could not choose settings path: unsupported setting.")
        try:
            value = provider()
        except Exception as error:
            return self._state(f"Could not choose settings path: {error}")
        return self._state() if value is None else self.edit(**{field: value})

    def cancel(self):
        self._draft = self._settings or ApplicationSettings()
        return self._state()

    def reset(self):
        self._draft = ApplicationSettings()
        return self._state()

    def save(self, candidate):
        prior = self._settings
        try:
            settings = validate_settings(candidate, self.executable_probe)
            self.repository.save(settings)
            for propagate in self.propagators:
                propagate(settings)
        except Exception as error:
            if prior is not None and not isinstance(error, SettingsPersistenceError):
                try:
                    self.repository.save(prior)
                except SettingsPersistenceError:
                    pass
            self._draft = prior or ApplicationSettings()
            return self._state(f"Could not save settings: {error}")
        self._settings = settings
        self._draft = settings
        return self._publish(self._state("Settings saved."))

    def save_values(self, **values):
        """Convert raw presentation values at the domain boundary, never in a widget."""
        try:
            return self.save(ApplicationSettings(**values))
        except (ApplicationSettingsError, TypeError, ValueError) as error:
            return self._state(f"Could not save settings: {error}")

    def save_draft(self):
        return self.save(self._draft or self._settings or ApplicationSettings())
