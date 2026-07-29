"""Renderer-independent immutable audio planning primitives."""
from dataclasses import dataclass
from app.domain.editing.time import TimeValue

@dataclass(frozen=True)
class Fade: start: TimeValue; duration: TimeValue
@dataclass(frozen=True)
class SilenceRegion: start: TimeValue; end: TimeValue
@dataclass(frozen=True)
class AudioPlan:
    gain_db: float = 0.0
    muted: bool = False
    fade_in: Fade | None = None
    fade_out: Fade | None = None
    normalize: bool = False
    duck_against: str | None = None
    def __post_init__(self):
        if isinstance(self.gain_db, bool) or not isinstance(self.gain_db, (int, float)): raise ValueError("gain_db must be numeric")
@dataclass(frozen=True)
class AudioMixPlan:
    track_ids: tuple[str, ...]
    plans: tuple[AudioPlan, ...] = ()
    def __post_init__(self):
        object.__setattr__(self, "track_ids", tuple(self.track_ids)); object.__setattr__(self, "plans", tuple(self.plans))
