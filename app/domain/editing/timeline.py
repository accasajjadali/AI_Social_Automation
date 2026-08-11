"""Pure immutable timeline operations for the editing domain."""
from dataclasses import replace
from typing import Callable
from uuid import uuid4

from app.domain.editing.models import Clip, Timeline, Track
from app.domain.editing.time import TimeValue


class TimelineError(Exception):
    """Base exception for timeline-domain operations."""


class TimelineValidationError(TimelineError):
    """Raised when a public timeline operation receives invalid input."""


class TrackNotFoundError(TimelineError):
    """Raised when a requested track is absent from a timeline."""


class ClipNotFoundError(TimelineError):
    """Raised when a requested clip is absent from a track."""


class DuplicateTrackError(TimelineError):
    """Raised when a timeline would contain duplicate track identifiers."""


class DuplicateClipError(TimelineError):
    """Raised when a track would contain duplicate clip identifiers."""


class ClipOverlapError(TimelineError):
    """Raised when clips on a track overlap."""


def _require_identifier(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise TimelineValidationError(f"{name} must be a non-empty string")


def _require_non_negative(value: TimeValue | float | int, name: str) -> TimeValue:
    try:
        normalized = TimeValue(value)
    except Exception as exc:
        raise TimelineValidationError(f"{name} must be a non-negative number") from exc
    if normalized < 0:
        raise TimelineValidationError(f"{name} must be a non-negative number")
    return normalized


def _canonical_clips(clips: tuple[Clip, ...] | list[Clip]) -> tuple[Clip, ...]:
    return tuple(sorted(clips, key=lambda clip: (clip.timeline_start, clip.id)))


def calculate_clip_duration(clip: Clip) -> TimeValue:
    if not isinstance(clip, Clip):
        raise TimelineValidationError("clip must be a Clip")
    return clip.source_out - clip.source_in


def calculate_clip_timeline_end(clip: Clip) -> TimeValue:
    return clip.timeline_start + calculate_clip_duration(clip)


def calculate_track_duration(track: Track) -> TimeValue:
    if not isinstance(track, Track):
        raise TimelineValidationError("track must be a Track")
    return max((calculate_clip_timeline_end(clip) for clip in track.clips), default=TimeValue())


def calculate_timeline_duration(timeline: Timeline) -> TimeValue:
    if not isinstance(timeline, Timeline):
        raise TimelineValidationError("timeline must be a Timeline")
    return max((calculate_track_duration(track) for track in timeline.tracks), default=TimeValue())


def clips_overlap(first: Clip, second: Clip) -> bool:
    """Return whether two clips overlap; boundary-touching clips do not."""
    if not isinstance(first, Clip) or not isinstance(second, Clip):
        raise TimelineValidationError("overlap checks require Clip instances")
    return (
        first.timeline_start < calculate_clip_timeline_end(second)
        and second.timeline_start < calculate_clip_timeline_end(first)
    )


def _validate_clip_timing(clip: Clip) -> None:
    if not isinstance(clip, Clip):
        raise TimelineValidationError("clip must be a Clip")
    _require_non_negative(clip.timeline_start, "timeline_start")
    _require_non_negative(clip.source_in, "source_in")
    _require_non_negative(clip.source_out, "source_out")
    if clip.source_out <= clip.source_in:
        raise TimelineValidationError("source_out must be greater than source_in")


def _validated_track_with_clips(track: Track, clips: tuple[Clip, ...] | list[Clip]) -> Track:
    if not isinstance(track, Track):
        raise TimelineValidationError("track must be a Track")
    ordered = _canonical_clips(clips)
    seen: set[str] = set()
    prior: Clip | None = None
    for clip in ordered:
        _validate_clip_timing(clip)
        if clip.id in seen:
            raise DuplicateClipError(f"duplicate clip identifier: {clip.id}")
        seen.add(clip.id)
        if prior is not None and clips_overlap(prior, clip):
            raise ClipOverlapError(f"clip overlaps clip {prior.id}")
        prior = clip
    return replace(track, clips=ordered)


def _timeline_with_tracks(timeline: Timeline, tracks: tuple[Track, ...] | list[Track]) -> Timeline:
    if not isinstance(timeline, Timeline):
        raise TimelineValidationError("timeline must be a Timeline")
    track_items = tuple(tracks)
    if any(not isinstance(track, Track) for track in track_items):
        raise TimelineValidationError("tracks must contain Track instances")
    return replace(timeline, tracks=track_items, duration=max((calculate_track_duration(track) for track in track_items), default=TimeValue()))


def add_track(timeline: Timeline, track: Track) -> Timeline:
    if not isinstance(track, Track):
        raise TimelineValidationError("track must be a Track")
    if any(existing.id == track.id for existing in timeline.tracks):
        raise DuplicateTrackError(f"duplicate track identifier: {track.id}")
    return _timeline_with_tracks(timeline, (*timeline.tracks, _validated_track_with_clips(track, track.clips)))


def remove_track(timeline: Timeline, track_id: str) -> Timeline:
    _require_identifier(track_id, "track_id")
    tracks = tuple(track for track in timeline.tracks if track.id != track_id)
    if len(tracks) == len(timeline.tracks):
        raise TrackNotFoundError(f"track not found: {track_id}")
    return _timeline_with_tracks(timeline, tracks)


def add_clip(track: Track, clip: Clip) -> Track:
    if any(existing.id == clip.id for existing in track.clips):
        raise DuplicateClipError(f"duplicate clip identifier: {clip.id}")
    return _validated_track_with_clips(track, (*track.clips, clip))


def remove_clip(track: Track, clip_id: str) -> Track:
    _require_identifier(clip_id, "clip_id")
    clips = tuple(clip for clip in track.clips if clip.id != clip_id)
    if len(clips) == len(track.clips):
        raise ClipNotFoundError(f"clip not found: {clip_id}")
    return _validated_track_with_clips(track, clips)


def _find_clip(track: Track, clip_id: str) -> Clip:
    _require_identifier(clip_id, "clip_id")
    for clip in track.clips:
        if clip.id == clip_id:
            return clip
    raise ClipNotFoundError(f"clip not found: {clip_id}")


def move_clip(track: Track, clip_id: str, timeline_start: TimeValue | float | int) -> Track:
    timeline_start = _require_non_negative(timeline_start, "timeline_start")
    original = _find_clip(track, clip_id)
    moved = replace(original, timeline_start=timeline_start)
    return _validated_track_with_clips(track, tuple(moved if clip.id == clip_id else clip for clip in track.clips))


def trim_clip(track: Track, clip_id: str, source_in: TimeValue | float | int, source_out: TimeValue | float | int) -> Track:
    source_in = _require_non_negative(source_in, "source_in")
    source_out = _require_non_negative(source_out, "source_out")
    if source_out <= source_in:
        raise TimelineValidationError("source_out must be greater than source_in")
    original = _find_clip(track, clip_id)
    trimmed = replace(original, source_in=source_in, source_out=source_out)
    return _validated_track_with_clips(track, tuple(trimmed if clip.id == clip_id else clip for clip in track.clips))


def split_clip(
    track: Track,
    clip_id: str,
    split_position: TimeValue | float | int,
    *,
    left_id: str | None = None,
    right_id: str | None = None,
    id_factory: Callable[[], str] | None = None,
) -> Track:
    split_position = _require_non_negative(split_position, "split_position")
    original = _find_clip(track, clip_id)
    end = calculate_clip_timeline_end(original)
    if not original.timeline_start < split_position < end:
        raise TimelineValidationError("split_position must be strictly inside the clip")
    make_id = id_factory or (lambda: str(uuid4()))
    left_id = left_id if left_id is not None else make_id()
    right_id = right_id if right_id is not None else make_id()
    _require_identifier(left_id, "left_id")
    _require_identifier(right_id, "right_id")
    if left_id == right_id:
        raise DuplicateClipError("split clip identifiers must be unique")
    existing_ids = {clip.id for clip in track.clips if clip.id != clip_id}
    if left_id in existing_ids or right_id in existing_ids:
        raise DuplicateClipError("split clip identifier already exists")
    split_source = original.source_in + (split_position - original.timeline_start)
    left = Clip(original.media, original.timeline_start, original.source_in, split_source, left_id)
    right = Clip(original.media, split_position, split_source, original.source_out, right_id)
    return _validated_track_with_clips(track, tuple(clip for clip in track.clips if clip.id != clip_id) + (left, right))
