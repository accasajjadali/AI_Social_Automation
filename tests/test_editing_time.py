from dataclasses import FrozenInstanceError
from decimal import Decimal
from fractions import Fraction

import pytest

from app.database.models import MediaAsset
from app.domain.editing import (
    Clip, FrameAlignmentError, FrameRate, FrameRateError, FrameRounding, Marker,
    MediaReference, TimeValue, TimecodeError, Timeline, Track, TrackType,
    ceil_to_frame, floor_to_frame, format_timecode, frame_duration, frame_to_time,
    is_frame_aligned, parse_timecode, round_to_frame, split_clip, time_to_frame,
)


@pytest.mark.parametrize(("value", "expected"), [
    (24, Fraction(24)), (Fraction(24000, 1001), Fraction(24000, 1001)),
    ("30000/1001", Fraction(30000, 1001)), ("23.976", Fraction(24000, 1001)),
    ("29.97", Fraction(30000, 1001)), ("59.94", Fraction(60000, 1001)),
])
def test_frame_rate_is_exact_and_normalized(value, expected):
    rate = FrameRate.from_value(value)
    assert rate.fraction == expected and FrameRate(expected.numerator, expected.denominator) == rate
    assert hash(rate) == hash(FrameRate(expected.numerator, expected.denominator))


@pytest.mark.parametrize("numerator, denominator", [(0, 1), (-1, 1), (1, 0), (1, -1), (True, 1)])
def test_invalid_frame_rates_are_domain_errors(numerator, denominator):
    with pytest.raises(FrameRateError):
        FrameRate(numerator, denominator)
    with pytest.raises(FrameRateError):
        FrameRate.from_value("nonsense")


def test_time_values_are_exact_immutable_and_arithmetic_is_deterministic():
    zero = TimeValue()
    half = TimeValue(Fraction(1, 2))
    assert zero == 0 and TimeValue(2).fraction == Fraction(2)
    assert half + half == TimeValue(1) and TimeValue(1) - half == half
    assert TimeValue(Decimal("0.1")).fraction == Fraction(1, 10)
    with pytest.raises(FrozenInstanceError):
        half.seconds = Fraction(1)
    with pytest.raises(Exception):
        TimeValue(float("nan"))
    with pytest.raises(Exception):
        TimeValue(float("inf"))


def test_frame_conversions_rounding_and_alignment_are_exact():
    rate = FrameRate(24)
    assert frame_to_time(24, rate) == TimeValue(1)
    assert frame_to_time(30, FrameRate(30000, 1001)) == TimeValue(Fraction(1001, 1000))
    assert time_to_frame(TimeValue(1), rate) == 24
    with pytest.raises(FrameAlignmentError):
        time_to_frame(TimeValue(Fraction(1, 25)), rate)
    assert time_to_frame(TimeValue(Fraction(1, 96)), rate, FrameRounding.NEAREST) == 0
    assert time_to_frame(TimeValue(Fraction(1, 32)), rate, FrameRounding.NEAREST) == 1
    assert time_to_frame(TimeValue(Fraction(1, 48)), rate, FrameRounding.NEAREST) == 1
    assert time_to_frame(TimeValue(Fraction(1, 32)), rate, FrameRounding.FLOOR) == 0
    assert time_to_frame(TimeValue(Fraction(1, 32)), rate, FrameRounding.CEIL) == 1
    assert frame_duration(rate) == TimeValue(Fraction(1, 24))
    assert is_frame_aligned(TimeValue(Fraction(1, 24)), rate)
    assert floor_to_frame(TimeValue(Fraction(1, 32)), rate) == TimeValue()
    assert ceil_to_frame(TimeValue(Fraction(1, 32)), rate) == TimeValue(Fraction(1, 24))
    assert round_to_frame(TimeValue(Fraction(1, 48)), rate) == TimeValue(Fraction(1, 24))


@pytest.mark.parametrize(("frames", "rate", "text"), [
    (0, FrameRate(24), "00:00:00:00"), (24, FrameRate(24), "00:00:01:00"),
    (24 * 60, FrameRate(24), "00:01:00:00"), (24 * 3600, FrameRate(24), "01:00:00:00"),
    (((27 * 60 + 15) * 60 + 10) * 24 + 5, FrameRate(24), "27:15:10:05"),
    (30, FrameRate(30000, 1001), "00:00:01:00"),
])
def test_non_drop_timecode_formats_and_parses(frames, rate, text):
    assert format_timecode(frames, rate) == text and parse_timecode(text, rate) == frames


@pytest.mark.parametrize("value", ["00:00:00:24", "00:60:00:00", "00:00:60:00", "-1:00:00:00", "00:00:00", "00:00:00:00:00", "aa:00:00:00", "00;00;00;00"])
def test_invalid_or_drop_frame_timecode_is_rejected(value):
    with pytest.raises(TimecodeError):
        parse_timecode(value, FrameRate(24))


def test_models_and_timeline_keep_exact_values_and_fractional_split():
    media = MediaReference(MediaAsset(id="asset", workspace_id="workspace"))
    original = Clip(media, 0, Fraction(1, 3), Fraction(4, 3), "whole")
    track = Track("Track", TrackType.VIDEO, (original,), "track")
    timeline = Timeline("30000/1001", 0, (track,))
    assert isinstance(timeline.frame_rate, FrameRate) and isinstance(timeline.duration, TimeValue)
    assert original.duration == TimeValue(1) and original.timeline_end == TimeValue(1)
    assert isinstance(Marker(Fraction(1, 3)).position, TimeValue)
    split = split_clip(track, "whole", Fraction(1, 2), left_id="left", right_id="right")
    assert split.clips[0].source_out == split.clips[1].source_in
    assert split.clips[0].timeline_end == split.clips[1].timeline_start
