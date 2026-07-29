"""Immutable editing-domain entities without rendering or persistence behavior."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from uuid import uuid4

from app.database.models import MediaAsset
from app.domain.editing.time import FrameRate, TimeValue


def _identifier() -> str:
    return str(uuid4())


def _timestamp() -> datetime:
    return datetime.now(timezone.utc)


def _require_nonempty_string(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def _require_non_negative_number(value: TimeValue, field_name: str) -> None:
    if value < 0:
        raise ValueError(f"{field_name} must be a non-negative number")


class TrackType(StrEnum):
    VIDEO = "VIDEO"
    AUDIO = "AUDIO"
    SUBTITLE = "SUBTITLE"


@dataclass(frozen=True)
class MediaReference:
    asset: MediaAsset

    def __post_init__(self) -> None:
        if not isinstance(self.asset, MediaAsset):
            raise TypeError("asset must be a MediaAsset")


@dataclass(frozen=True)
class Clip:
    media: MediaReference
    timeline_start: TimeValue
    source_in: TimeValue
    source_out: TimeValue
    id: str = field(default_factory=_identifier)

    def __post_init__(self) -> None:
        if not isinstance(self.media, MediaReference):
            raise TypeError("media must be a MediaReference")
        _require_nonempty_string(self.id, "id")
        for field_name in ("timeline_start", "source_in", "source_out"):
            try:
                object.__setattr__(self, field_name, TimeValue(getattr(self, field_name)))
            except Exception as exc:
                raise ValueError(f"{field_name} must be a valid time") from exc
        _require_non_negative_number(self.timeline_start, "timeline_start")
        _require_non_negative_number(self.source_in, "source_in")
        _require_non_negative_number(self.source_out, "source_out")
        if self.source_out <= self.source_in:
            raise ValueError("source_out must be greater than source_in")

    @property
    def duration(self) -> TimeValue:
        """The source duration represented by this clip, in seconds."""
        return self.source_out - self.source_in

    @property
    def timeline_end(self) -> TimeValue:
        """The exclusive end position of this clip on its timeline."""
        return self.timeline_start + self.duration


@dataclass(frozen=True)
class Marker:
    position: TimeValue
    label: str | None = None

    def __post_init__(self) -> None:
        try:
            object.__setattr__(self, "position", TimeValue(self.position))
        except Exception as exc:
            raise ValueError("position must be a valid time") from exc
        _require_non_negative_number(self.position, "position")
        if self.label is not None and not isinstance(self.label, str):
            raise TypeError("label must be a string or None")


@dataclass(frozen=True)
class Track:
    name: str
    track_type: TrackType
    clips: tuple[Clip, ...] = ()
    id: str = field(default_factory=_identifier)

    def __post_init__(self) -> None:
        _require_nonempty_string(self.id, "id")
        _require_nonempty_string(self.name, "name")
        if not isinstance(self.track_type, TrackType):
            raise TypeError("track_type must be a TrackType")
        clips = tuple(self.clips)
        if any(not isinstance(clip, Clip) for clip in clips):
            raise TypeError("clips must contain Clip instances")
        object.__setattr__(self, "clips", clips)


@dataclass(frozen=True)
class Timeline:
    frame_rate: FrameRate
    duration: TimeValue
    tracks: tuple[Track, ...] = ()

    def __post_init__(self) -> None:
        try:
            object.__setattr__(self, "frame_rate", FrameRate.from_value(self.frame_rate))
            object.__setattr__(self, "duration", TimeValue(self.duration))
        except Exception as exc:
            raise ValueError("frame_rate and duration must be valid") from exc
        _require_non_negative_number(self.duration, "duration")
        tracks = tuple(self.tracks)
        if any(not isinstance(track, Track) for track in tracks):
            raise TypeError("tracks must contain Track instances")
        object.__setattr__(self, "tracks", tracks)


@dataclass(frozen=True)
class Project:
    name: str
    timeline: Timeline
    id: str = field(default_factory=_identifier)
    created_at: datetime = field(default_factory=_timestamp)
    modified_at: datetime = field(default_factory=_timestamp)

    def __post_init__(self) -> None:
        _require_nonempty_string(self.id, "id")
        _require_nonempty_string(self.name, "name")
        if not isinstance(self.timeline, Timeline):
            raise TypeError("timeline must be a Timeline")
        if not isinstance(self.created_at, datetime) or not isinstance(self.modified_at, datetime):
            raise TypeError("timestamps must be datetime instances")


@dataclass(frozen=True)
class ExportProfile:
    name: str
    width: int
    height: int
    fps: FrameRate
    bitrate: int

    def __post_init__(self) -> None:
        _require_nonempty_string(self.name, "name")
        for value, field_name in ((self.width, "width"), (self.height, "height"), (self.bitrate, "bitrate")):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{field_name} must be a positive integer")
        try:
            object.__setattr__(self, "fps", FrameRate.from_value(self.fps))
        except Exception as exc:
            raise ValueError("fps must be a positive frame rate") from exc
