from dataclasses import FrozenInstanceError

import pytest

from app.database.models import MediaAsset
from app.domain.editing import (
    Clip, ClipNotFoundError, ClipOverlapError, DuplicateClipError, DuplicateTrackError,
    MediaReference, Timeline, TimelineValidationError, Track, TrackNotFoundError, TrackType,
    add_clip, add_track, calculate_clip_duration, calculate_clip_timeline_end,
    calculate_timeline_duration, calculate_track_duration, clips_overlap, move_clip,
    remove_clip, remove_track, split_clip, trim_clip,
)


def reference():
    return MediaReference(MediaAsset(id="asset", workspace_id="workspace"))


def clip(identifier="clip", start=0.0, source_in=0.0, source_out=5.0):
    return Clip(reference(), start, source_in, source_out, identifier)


def track(clips=(), identifier="track"):
    return Track("Track", TrackType.VIDEO, clips, identifier)


def timeline(tracks=()):
    return Timeline(24.0, 0.0, tracks)


def test_clip_duration_and_timeline_end_are_derived():
    item = clip(start=2, source_in=1, source_out=4)
    assert item.duration == calculate_clip_duration(item) == 3
    assert item.timeline_end == calculate_clip_timeline_end(item) == 5


def test_empty_and_populated_durations_are_calculated():
    empty = track()
    populated = track((clip("a", 2, 0, 3), clip("b", 0, 0, 1)))
    assert calculate_track_duration(empty) == 0
    assert calculate_track_duration(populated) == 5
    assert calculate_timeline_duration(timeline()) == 0
    assert calculate_timeline_duration(timeline((empty, populated))) == 5


def test_add_and_remove_track_are_immutable_and_recalculate_duration():
    original = timeline()
    added = add_track(original, track((clip(),)))
    assert original.tracks == () and added.duration == 5 and added.tracks[0].id == "track"
    removed = remove_track(added, "track")
    assert removed.tracks == () and removed.duration == 0 and added.tracks


def test_track_errors_are_domain_specific():
    item = track(identifier="one")
    with pytest.raises(DuplicateTrackError):
        add_track(timeline((item,)), item)
    with pytest.raises(TrackNotFoundError):
        remove_track(timeline(), "missing")


def test_add_clip_orders_canonically_and_does_not_mutate_track():
    original = track((clip("later", 5),))
    updated = add_clip(original, clip("early", 1, 0, 1))
    assert tuple(item.id for item in updated.clips) == ("early", "later")
    assert tuple(item.id for item in original.clips) == ("later",)
    assert isinstance(updated.clips, tuple)


def test_clip_validation_and_overlap_policy():
    base = track((clip("a", 0, 0, 5),))
    assert add_clip(base, clip("touch", 5, 0, 1)).clips[-1].id == "touch"
    with pytest.raises(DuplicateClipError):
        add_clip(base, clip("a", 5, 0, 1))
    with pytest.raises(ClipOverlapError):
        add_clip(base, clip("overlap", 4, 0, 2))
    assert clips_overlap(clip("first", 0, 0, 5), clip("second", 4, 0, 2))
    assert not clips_overlap(clip("first", 0, 0, 5), clip("second", 5, 0, 2))
    with pytest.raises(ValueError):
        clip("invalid", 0, 2, 2)
    with pytest.raises(ValueError):
        clip("negative", -1, 0, 1)


def test_remove_move_and_trim_preserve_immutable_clip_relationships():
    original_clip = clip("a", 0, 1, 3)
    original = track((original_clip, clip("b", 6, 0, 1)))
    moved = move_clip(original, "a", 3)
    assert moved.clips[0].timeline_start == 3
    assert moved.clips[0].media is original_clip.media and moved.clips[0].source_in == 1
    assert original_clip.timeline_start == 0
    trimmed = trim_clip(moved, "a", 1.5, 2.5)
    assert trimmed.clips[0].duration == 1 and moved.clips[0].duration == 2
    removed = remove_clip(trimmed, "a")
    assert tuple(item.id for item in removed.clips) == ("b",)
    with pytest.raises(ClipNotFoundError):
        remove_clip(original, "missing")
    with pytest.raises(ClipOverlapError):
        move_clip(original, "a", 5.5)
    with pytest.raises(ClipOverlapError):
        trim_clip(track((clip("a", 0, 0, 2), clip("b", 3, 0, 1))), "a", 0, 4)
    with pytest.raises(TimelineValidationError):
        trim_clip(original, "a", 2, 2)


def test_split_creates_contiguous_unique_immutable_clips_in_order():
    original = track((clip("whole", 2, 4, 10),))
    split = split_clip(original, "whole", 5, left_id="left", right_id="right")
    left, right = split.clips
    assert (left.id, right.id) == ("left", "right")
    assert left.duration + right.duration == 6
    assert left.source_out == right.source_in == 7
    assert left.timeline_end == right.timeline_start == 5
    assert left.media is right.media is original.clips[0].media
    assert original.clips[0].id == "whole"
    for point in (2, 8, 1):
        with pytest.raises(TimelineValidationError):
            split_clip(original, "whole", point, left_id="left", right_id="right")
    with pytest.raises(DuplicateClipError):
        split_clip(original, "whole", 5, left_id="same", right_id="same")


def test_timeline_recalculation_after_track_replacement_is_explicit():
    original_track = track((clip("a", 0, 0, 2),), "track")
    base = timeline((original_track,))
    extended = trim_clip(original_track, "a", 0, 4)
    updated = remove_track(base, "track")
    updated = add_track(updated, extended)
    assert base.duration == 0  # Timeline construction deliberately does not infer duration.
    assert updated.duration == 4


def test_public_objects_remain_frozen():
    item = clip()
    with pytest.raises(FrozenInstanceError):
        item.timeline_start = 2
