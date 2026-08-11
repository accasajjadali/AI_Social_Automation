"""Higher-level immutable editing operations and structural validation."""
from dataclasses import replace

from app.domain.editing.models import Clip, MediaReference, Timeline, Track
from app.domain.editing.time import TimeValue
from app.domain.editing.timeline import (
    ClipNotFoundError, ClipOverlapError, DuplicateClipError, TimelineValidationError,
    _validated_track_with_clips, add_clip, calculate_timeline_duration, remove_clip,
)


class EditingOperationError(TimelineValidationError):
    """Raised when a higher-level editing operation cannot be applied."""


def validate_track(track: Track) -> tuple[str, ...]:
    """Return stable structural validation messages without mutating the track."""
    errors: list[str] = []
    if tuple(track.clips) != tuple(sorted(track.clips, key=lambda clip: (clip.timeline_start, clip.id))):
        errors.append("clips are not canonically ordered")
    try:
        _validated_track_with_clips(track, track.clips)
    except (DuplicateClipError, ClipOverlapError, TimelineValidationError) as exc:
        errors.append(str(exc))
    return tuple(errors)


def validate_timeline(timeline: Timeline) -> tuple[str, ...]:
    errors: list[str] = []
    identifiers = [track.id for track in timeline.tracks]
    if len(set(identifiers)) != len(identifiers):
        errors.append("duplicate track identifiers")
    for track in timeline.tracks:
        errors.extend(f"track {track.id}: {error}" for error in validate_track(track))
    if timeline.duration != calculate_timeline_duration(timeline):
        errors.append("timeline duration is stale")
    return tuple(errors)


def lift_clip(track: Track, clip_id: str) -> Track:
    """Remove a clip without changing the timeline position of later clips."""
    return remove_clip(track, clip_id)


def ripple_delete(track: Track, clip_id: str) -> Track:
    clip = next((item for item in track.clips if item.id == clip_id), None)
    if clip is None:
        raise ClipNotFoundError(f"clip not found: {clip_id}")
    duration = clip.duration
    remaining = tuple(
        replace(item, timeline_start=item.timeline_start - duration) if item.timeline_start >= clip.timeline_end else item
        for item in track.clips if item.id != clip_id
    )
    return _validated_track_with_clips(track, remaining)


def insert_clip(track: Track, clip: Clip) -> Track:
    """Insert a clip, shifting clips at/after its start by its exact duration."""
    if any(item.id == clip.id for item in track.clips):
        raise DuplicateClipError(f"duplicate clip identifier: {clip.id}")
    displaced = tuple(
        replace(item, timeline_start=item.timeline_start + clip.duration) if item.timeline_start >= clip.timeline_start else item
        for item in track.clips
    )
    return _validated_track_with_clips(track, (*displaced, clip))


def insert_gap(track: Track, position: TimeValue | int | float, duration: TimeValue | int | float) -> Track:
    position, duration = TimeValue(position), TimeValue(duration)
    if position < 0 or duration <= 0:
        raise EditingOperationError("gap position must be non-negative and duration must be greater than zero")
    return _validated_track_with_clips(
        track,
        tuple(replace(item, timeline_start=item.timeline_start + duration) if item.timeline_start >= position else item for item in track.clips),
    )


def track_gaps(track: Track) -> tuple[tuple[TimeValue, TimeValue], ...]:
    """Return (start, duration) gaps between ordered clips; trailing infinity is omitted."""
    ordered = tuple(sorted(track.clips, key=lambda clip: (clip.timeline_start, clip.id)))
    cursor = TimeValue()
    gaps: list[tuple[TimeValue, TimeValue]] = []
    for clip in ordered:
        if clip.timeline_start > cursor:
            gaps.append((cursor, clip.timeline_start - cursor))
        cursor = max(cursor, clip.timeline_end)
    return tuple(gaps)


def replace_clip_media(track: Track, clip_id: str, media: MediaReference) -> Track:
    if not isinstance(media, MediaReference):
        raise EditingOperationError("media must be a MediaReference")
    if not any(item.id == clip_id for item in track.clips):
        raise ClipNotFoundError(f"clip not found: {clip_id}")
    return _validated_track_with_clips(track, tuple(replace(item, media=media) if item.id == clip_id else item for item in track.clips))


def duplicate_clip(track: Track, clip_id: str, destination: TimeValue | int | float, new_id: str) -> Track:
    if not isinstance(new_id, str) or not new_id.strip():
        raise EditingOperationError("new_id must be a non-empty string")
    if any(item.id == new_id for item in track.clips):
        raise DuplicateClipError(f"duplicate clip identifier: {new_id}")
    source = next((item for item in track.clips if item.id == clip_id), None)
    if source is None:
        raise ClipNotFoundError(f"clip not found: {clip_id}")
    return add_clip(track, replace(source, id=new_id, timeline_start=TimeValue(destination)))
