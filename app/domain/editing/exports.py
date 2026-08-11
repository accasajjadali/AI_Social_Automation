"""Export profile catalogue and local destination planning."""
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from app.domain.editing.time import FrameRate

class OverwritePolicy(StrEnum): FAIL="fail"; OVERWRITE="overwrite"
@dataclass(frozen=True)
class ExportSpec:
    name: str; width: int; height: int; fps: FrameRate; video_bitrate: int; audio_bitrate: int=128000; container: str="mp4"; video_codec: str="h264"; audio_codec: str="aac"
    def __post_init__(self):
        object.__setattr__(self,"fps",FrameRate.from_value(self.fps))
        if not self.name.strip() or self.width<=0 or self.height<=0 or self.video_bitrate<=0 or self.audio_bitrate<=0: raise ValueError("invalid export specification")
    @property
    def extension(self)->str: return f".{self.container}"
PRESETS={
 "youtube_landscape":ExportSpec("YouTube Landscape",1920,1080,FrameRate(30),8_000_000),
 "youtube_shorts":ExportSpec("YouTube Shorts",1080,1920,FrameRate(30),8_000_000),
 "instagram_reels":ExportSpec("Instagram Reels",1080,1920,FrameRate(30),8_000_000),
 "facebook_reels":ExportSpec("Facebook Reels",1080,1920,FrameRate(30),8_000_000),
 "tiktok":ExportSpec("TikTok",1080,1920,FrameRate(30),8_000_000),
}
@dataclass(frozen=True)
class ExportRequest: profile: ExportSpec; destination: Path; overwrite: OverwritePolicy=OverwritePolicy.FAIL
@dataclass(frozen=True)
class ExportPlan: request: ExportRequest; final_path: Path
def plan_export(request: ExportRequest)->ExportPlan:
    path=Path(request.destination)
    if path.suffix.lower()!=request.profile.extension: path=path.with_suffix(request.profile.extension)
    if path.exists() and request.overwrite is OverwritePolicy.FAIL: raise FileExistsError("export destination already exists")
    return ExportPlan(request,path)
