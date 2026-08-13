"""Bounded local FFmpeg sampling for vision analysis; source media is read-only."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path
import subprocess
import tempfile


class VideoFrameSamplingError(ValueError):
    """Safe local sampling failure."""


@dataclass(frozen=True)
class SampledVideoFrame:
    sequence: int
    position_ratio: float
    jpeg_base64: str


class VideoFrameSampler:
    def __init__(self, ffmpeg: str = "ffmpeg", *, runner=subprocess.run, timeout_seconds: float = 30.0) -> None:
        if not isinstance(ffmpeg, str) or not ffmpeg.strip() or timeout_seconds <= 0:
            raise ValueError("FFmpeg and a positive timeout are required.")
        self._ffmpeg, self._runner, self._timeout = ffmpeg, runner, timeout_seconds

    def sample(self, source_path: str | Path, *, count: int = 6) -> tuple[SampledVideoFrame, ...]:
        source = Path(source_path).resolve()
        if not source.is_file():
            raise VideoFrameSamplingError("The selected source video is unavailable.")
        if isinstance(count, bool) or not isinstance(count, int) or count < 3 or count > 12:
            raise VideoFrameSamplingError("Frame sample count must be between 3 and 12.")
        ratios = tuple((index + 1) / (count + 1) for index in range(count))
        results: list[SampledVideoFrame] = []
        try:
            with tempfile.TemporaryDirectory(prefix="ai-media-frames-") as directory:
                root = Path(directory)
                for sequence, ratio in enumerate(ratios, 1):
                    destination = root / f"frame-{sequence:02d}.jpg"
                    # -ss uses a percentage position without requiring a separate probe;
                    # -frames:v 1 and scale bound memory and request size.
                    arguments = (
                        self._ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
                        "-ss", f"{ratio * 100:.3f}%", "-i", str(source),
                        "-frames:v", "1", "-vf",
                        "scale='min(960,iw)':-2", "-q:v", "3", "-y", str(destination),
                    )
                    completed = self._runner(
                        arguments, shell=False, capture_output=True, timeout=self._timeout, check=False
                    )
                    if completed.returncode != 0 or not destination.is_file() or destination.stat().st_size == 0:
                        raise VideoFrameSamplingError("A representative video frame could not be extracted.")
                    results.append(SampledVideoFrame(
                        sequence, ratio, base64.b64encode(destination.read_bytes()).decode("ascii")
                    ))
            return tuple(results)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise VideoFrameSamplingError(
                "Video frame extraction did not complete. Confirm FFmpeg is available."
            ) from error
