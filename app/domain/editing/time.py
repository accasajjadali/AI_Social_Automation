"""Exact, immutable frame and time arithmetic for the editing domain."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from fractions import Fraction
from math import isfinite
import re
from typing import Any
from functools import total_ordering


class TimeSystemError(Exception):
    """Base class for editing time-system errors."""


class TimeValidationError(TimeSystemError):
    """Raised when a time value is invalid."""


class FrameRateError(TimeValidationError):
    """Raised when a frame-rate value is invalid."""


class FrameAlignmentError(TimeSystemError):
    """Raised when exact frame alignment is required but unavailable."""


class TimecodeError(TimeSystemError):
    """Raised when non-drop-frame timecode is malformed or unsupported."""


_INTEGER = re.compile(r"^[+-]?\d+$")
_DECIMAL = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
_BROADCAST_ALIASES = {
    "23.976": Fraction(24000, 1001),
    "29.97": Fraction(30000, 1001),
    "59.94": Fraction(60000, 1001),
}


def _fraction_from_value(value: Any, *, error_type: type[TimeValidationError], name: str) -> Fraction:
    if isinstance(value, bool):
        raise error_type(f"{name} must not be a boolean")
    if isinstance(value, TimeValue):
        return value.seconds
    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise error_type(f"{name} must be finite")
        return Fraction(value)
    if isinstance(value, float):
        if not isfinite(value):
            raise error_type(f"{name} must be finite")
        return Fraction(Decimal(str(value)))
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise error_type(f"{name} must not be blank")
        try:
            if "/" in text:
                numerator, denominator = text.split("/", 1)
                if not _INTEGER.fullmatch(numerator) or not _INTEGER.fullmatch(denominator):
                    raise ValueError
                return Fraction(int(numerator), int(denominator))
            if not _DECIMAL.fullmatch(text):
                raise ValueError
            return Fraction(Decimal(text))
        except (InvalidOperation, ValueError, ZeroDivisionError) as exc:
            raise error_type(f"invalid {name}: {value!r}") from exc
    raise error_type(f"invalid {name}: {value!r}")


@dataclass(frozen=True, init=False)
class FrameRate:
    """A normalized positive rational number of frames per second."""

    numerator: int
    denominator: int

    def __init__(self, numerator: int, denominator: int = 1) -> None:
        if isinstance(numerator, bool) or isinstance(denominator, bool):
            raise FrameRateError("frame rate components must not be booleans")
        if not isinstance(numerator, int) or not isinstance(denominator, int):
            raise FrameRateError("frame rate components must be integers")
        if numerator <= 0 or denominator <= 0:
            raise FrameRateError("frame rate components must be greater than zero")
        normalized = Fraction(numerator, denominator)
        object.__setattr__(self, "numerator", normalized.numerator)
        object.__setattr__(self, "denominator", normalized.denominator)

    @classmethod
    def from_value(cls, value: Any) -> "FrameRate":
        if isinstance(value, cls):
            return value
        if isinstance(value, str) and value.strip() in _BROADCAST_ALIASES:
            fraction = _BROADCAST_ALIASES[value.strip()]
        else:
            fraction = _fraction_from_value(value, error_type=FrameRateError, name="frame rate")
        if fraction <= 0:
            raise FrameRateError("frame rate must be greater than zero")
        return cls(fraction.numerator, fraction.denominator)

    @property
    def fraction(self) -> Fraction:
        return Fraction(self.numerator, self.denominator)

    @property
    def nominal_fps(self) -> int:
        """SMPTE non-drop label rate; broadcast 1000/1001 rates use 30/60 labels."""
        aliases = {Fraction(24000, 1001): 24, Fraction(30000, 1001): 30, Fraction(60000, 1001): 60}
        return aliases.get(self.fraction, self.numerator // self.denominator if self.denominator == 1 else round(float(self.fraction)))

    def __str__(self) -> str:
        return str(self.numerator) if self.denominator == 1 else f"{self.numerator}/{self.denominator}"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, FrameRate):
            return self.fraction == other.fraction
        if isinstance(other, bool):
            return False
        if isinstance(other, int):
            return self.fraction == other
        return False

    def __hash__(self) -> int:
        return hash(self.fraction)


@total_ordering
@dataclass(frozen=True, init=False)
class TimeValue:
    """An exact rational duration or timeline position in seconds."""

    seconds: Fraction

    def __init__(self, seconds: Any = 0) -> None:
        object.__setattr__(self, "seconds", _fraction_from_value(seconds, error_type=TimeValidationError, name="time"))

    @property
    def numerator(self) -> int:
        return self.seconds.numerator

    @property
    def denominator(self) -> int:
        return self.seconds.denominator

    @property
    def fraction(self) -> Fraction:
        return self.seconds

    def __add__(self, other: Any) -> "TimeValue":
        return TimeValue(self.seconds + _fraction_from_value(other, error_type=TimeValidationError, name="time"))

    def __sub__(self, other: Any) -> "TimeValue":
        return TimeValue(self.seconds - _fraction_from_value(other, error_type=TimeValidationError, name="time"))

    def __mul__(self, other: Any) -> "TimeValue":
        return TimeValue(self.seconds * _fraction_from_value(other, error_type=TimeValidationError, name="multiplier"))

    def __truediv__(self, other: Any) -> "TimeValue":
        divisor = _fraction_from_value(other, error_type=TimeValidationError, name="divisor")
        if not divisor:
            raise TimeValidationError("divisor must not be zero")
        return TimeValue(self.seconds / divisor)

    def _comparison_fraction(self, other: Any) -> Fraction | Any:
        try:
            return _fraction_from_value(other, error_type=TimeValidationError, name="time")
        except TimeValidationError:
            return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, TimeValue):
            return self.seconds == other.seconds
        value = self._comparison_fraction(other)
        return NotImplemented if value is NotImplemented else self.seconds == value

    def __lt__(self, other: Any) -> bool:
        value = self._comparison_fraction(other)
        if value is NotImplemented:
            return NotImplemented
        return self.seconds < value

    def __le__(self, other: Any) -> bool:
        value = self._comparison_fraction(other)
        if value is NotImplemented:
            return NotImplemented
        return self.seconds <= value

    def __float__(self) -> float:
        return float(self.seconds)

    def __hash__(self) -> int:
        return hash(self.seconds)

    def __repr__(self) -> str:
        return f"TimeValue({self.seconds!r})"


class FrameRounding(StrEnum):
    FLOOR = "floor"
    CEIL = "ceil"
    NEAREST = "nearest"
    EXACT = "exact"


def _frame_count(value: Any, *, allow_negative: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TimeValidationError("frame count must be an integer")
    if not allow_negative and value < 0:
        raise TimeValidationError("frame count must be non-negative")
    return value


def _rate(value: FrameRate | Any) -> FrameRate:
    return FrameRate.from_value(value)


def frame_duration(frame_rate: FrameRate | Any) -> TimeValue:
    return TimeValue(1 / _rate(frame_rate).fraction)


def frame_to_time(frame_count: int, frame_rate: FrameRate | Any) -> TimeValue:
    return TimeValue(Fraction(_frame_count(frame_count), 1) / _rate(frame_rate).fraction)


def time_to_frame(time: TimeValue | Any, frame_rate: FrameRate | Any, rounding: FrameRounding = FrameRounding.EXACT) -> int:
    value = TimeValue(time).fraction
    if value < 0:
        raise TimeValidationError("time must be non-negative")
    if not isinstance(rounding, FrameRounding):
        raise TimeValidationError("rounding must be a FrameRounding")
    exact = value * _rate(frame_rate).fraction
    floor = exact.numerator // exact.denominator
    if rounding is FrameRounding.FLOOR:
        return floor
    if rounding is FrameRounding.CEIL:
        return floor if exact.denominator == 1 else floor + 1
    if rounding is FrameRounding.NEAREST:
        # For non-negative values, ties go upward (half away from zero).
        return floor + (1 if exact - floor >= Fraction(1, 2) else 0)
    if exact.denominator != 1:
        raise FrameAlignmentError("time does not fall on a frame boundary")
    return exact.numerator


def is_frame_aligned(time: TimeValue | Any, frame_rate: FrameRate | Any) -> bool:
    try:
        time_to_frame(time, frame_rate, FrameRounding.EXACT)
    except FrameAlignmentError:
        return False
    return True


def floor_to_frame(time: TimeValue | Any, frame_rate: FrameRate | Any) -> TimeValue:
    return frame_to_time(time_to_frame(time, frame_rate, FrameRounding.FLOOR), frame_rate)


def ceil_to_frame(time: TimeValue | Any, frame_rate: FrameRate | Any) -> TimeValue:
    return frame_to_time(time_to_frame(time, frame_rate, FrameRounding.CEIL), frame_rate)


def round_to_frame(time: TimeValue | Any, frame_rate: FrameRate | Any) -> TimeValue:
    return frame_to_time(time_to_frame(time, frame_rate, FrameRounding.NEAREST), frame_rate)


def format_timecode(frame_count: int, frame_rate: FrameRate | Any) -> str:
    total = _frame_count(frame_count)
    nominal = _rate(frame_rate).nominal_fps
    seconds, frames = divmod(total, nominal)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}:{frames:02d}"


def parse_timecode(value: str, frame_rate: FrameRate | Any) -> int:
    if not isinstance(value, str):
        raise TimecodeError("timecode must be a string")
    if ";" in value:
        raise TimecodeError("drop-frame timecode is not supported")
    parts = value.split(":")
    if len(parts) != 4 or any(not part or not part.isdigit() for part in parts):
        raise TimecodeError("timecode must use HH:MM:SS:FF")
    hours, minutes, seconds, frames = (int(part) for part in parts)
    nominal = _rate(frame_rate).nominal_fps
    if minutes >= 60 or seconds >= 60 or frames >= nominal:
        raise TimecodeError("timecode component is out of range")
    return (((hours * 60 + minutes) * 60 + seconds) * nominal) + frames
