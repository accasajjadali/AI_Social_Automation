"""Exact subtitle models plus conservative SRT parsing and formatting."""
from dataclasses import dataclass, field
import re
from app.domain.editing.time import TimeValue

class SubtitleError(Exception): pass
@dataclass(frozen=True)
class SubtitleStyle:
    font_family: str = "Arial"; font_size: int = 42; color: str = "white"
@dataclass(frozen=True)
class SubtitleCue:
    start: TimeValue; end: TimeValue; text: str
    def __post_init__(self):
        object.__setattr__(self, "start", TimeValue(self.start)); object.__setattr__(self, "end", TimeValue(self.end))
        if self.start < 0 or self.end <= self.start or not self.text.strip(): raise SubtitleError("invalid subtitle cue")
@dataclass(frozen=True)
class SubtitleTrack:
    cues: tuple[SubtitleCue, ...]; style: SubtitleStyle = field(default_factory=SubtitleStyle)
    def __post_init__(self): object.__setattr__(self, "cues", tuple(sorted(self.cues, key=lambda cue: (cue.start, cue.end))))
@dataclass(frozen=True)
class SubtitleExportPlan: mode: str; destination: str
def _parse_timestamp(value: str) -> TimeValue:
    match = re.fullmatch(r"(\d+):(\d{2}):(\d{2}),(\d{3})", value)
    if not match: raise SubtitleError("invalid SRT timestamp")
    h,m,s,ms = map(int, match.groups())
    if m >= 60 or s >= 60: raise SubtitleError("invalid SRT timestamp")
    return TimeValue(h * 3600 + m * 60 + s) + TimeValue(ms) / 1000
def _format_timestamp(value: TimeValue) -> str:
    milliseconds = int(value.fraction * 1000); seconds, ms = divmod(milliseconds,1000); minutes, sec=divmod(seconds,60); hours, minute=divmod(minutes,60)
    return f"{hours:02d}:{minute:02d}:{sec:02d},{ms:03d}"
def parse_srt(text: str) -> SubtitleTrack:
    cues=[]
    for block in re.split(r"\r?\n\r?\n", text.strip()):
        lines=block.splitlines()
        if len(lines)<3 or " --> " not in lines[1]: raise SubtitleError("invalid SRT cue")
        start,end=lines[1].split(" --> ",1); cues.append(SubtitleCue(_parse_timestamp(start),_parse_timestamp(end), "\n".join(lines[2:])))
    return SubtitleTrack(tuple(cues))
def format_srt(track: SubtitleTrack) -> str:
    return "\n\n".join(f"{index}\n{_format_timestamp(cue.start)} --> {_format_timestamp(cue.end)}\n{cue.text}" for index,cue in enumerate(track.cues,1)) + ("\n" if track.cues else "")
