"""Capability-gated local reframing with an explicit manual fallback."""
from dataclasses import dataclass
from typing import Protocol
class ReframeUnavailable(ValueError): pass
@dataclass(frozen=True)
class Crop: left: float; top: float; width: float; height: float
@dataclass(frozen=True)
class ReframeResult: crop: Crop; mode: str; warning: str|None=None
class FaceDetector(Protocol):
 def detect(self, source_path: str): ...
class ReframeService:
 def __init__(self,detector=None):self.detector=detector
 @property
 def available(self):return self.detector is not None
 def manual(self,crop):
  if not all(0<=v<=1 for v in (crop.left,crop.top,crop.width,crop.height)) or crop.width<=0 or crop.height<=0 or crop.left+crop.width>1 or crop.top+crop.height>1:raise ValueError('Manual crop is invalid.')
  return ReframeResult(crop,'manual')
 def face_focused(self,source_path):
  if self.detector is None:raise ReframeUnavailable('Face-focused reframing is not available. Use manual crop.')
  crop=self.detector.detect(source_path)
  return self.manual(crop).__class__(crop,'detected')
