"""Portable FFmpeg/FFprobe discovery; local paths are never persisted by this module."""
from __future__ import annotations
from dataclasses import dataclass
import os, shutil, subprocess

class RenderToolError(ValueError): pass
@dataclass(frozen=True)
class RenderTools: ffmpeg: str; ffprobe: str; ffmpeg_version: str; ffprobe_version: str
class RenderToolResolver:
    def _one(self,name, configured):
        path=configured or os.environ.get(f"AI_MEDIA_STUDIO_{name.upper()}_PATH") or shutil.which(name)
        if not path: raise RenderToolError(f"{name} is unavailable. Configure its executable path or PATH.")
        try: result=subprocess.run((path,'-version'),shell=False,capture_output=True,text=True,timeout=5,check=False)
        except (OSError,subprocess.TimeoutExpired) as error: raise RenderToolError(f"{name} could not be validated.") from error
        line=(result.stdout or '').splitlines()[0] if result.returncode==0 and result.stdout else ''
        if f'{name} version' not in line.casefold(): raise RenderToolError(f"Configured {name} is invalid.")
        return path,line[:160]
    def resolve(self,ffmpeg_path=None,ffprobe_path=None):
        ffmpeg,ffmpeg_version=self._one('ffmpeg',ffmpeg_path);ffprobe,ffprobe_version=self._one('ffprobe',ffprobe_path)
        return RenderTools(ffmpeg,ffprobe,ffmpeg_version,ffprobe_version)
