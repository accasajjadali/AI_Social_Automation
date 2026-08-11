"""Provider-neutral transcript contracts; no engine or network implementation."""
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

class TranscriptState(StrEnum): PENDING='pending'; PROCESSING='processing'; COMPLETED='completed'; NO_SPEECH='no_speech'; UNSUPPORTED='unsupported'; CANCELLED='cancelled'; FAILED='failed'; STALE='stale'
@dataclass(frozen=True)
class TranscriptSegment:
 start_seconds: float; end_seconds: float; text: str; confidence: float|None=None
 def __post_init__(self):
  if self.start_seconds<0 or self.end_seconds<=self.start_seconds or not self.text.strip(): raise ValueError('Invalid transcript segment.')
@dataclass(frozen=True)
class Transcript:
 source_fingerprint:str; language:str; text:str; segments:tuple[TranscriptSegment,...]; provider_id:str
 def __post_init__(self):
  if not self.source_fingerprint or not self.language or not self.provider_id: raise ValueError('Transcript identity is required.')
  if not self.text.strip() and self.segments: raise ValueError('Transcript text is required.')
  if any(a.end_seconds>b.start_seconds for a,b in zip(self.segments,self.segments[1:])): raise ValueError('Transcript segments must be ordered.')
class TranscriptEngine(Protocol):
 def acquire(self, source_path:str, language:str|None=None) -> Transcript: ...
