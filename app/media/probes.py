"""Read-only local media-probe contracts and filesystem fallback."""
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable
import json, math, shutil, subprocess
from app.media.files import validate_local_file

def _parse_optional_string(value):
    if not isinstance(value, str): return None
    return value.strip() or None

def _parse_positive_integer(value):
    if isinstance(value, bool): return None
    if isinstance(value, int): return value if value > 0 else None
    if not isinstance(value, str): return None
    value = value.strip()
    if not value or not value.isascii() or not value.isdecimal(): return None
    parsed = int(value)
    return parsed if parsed > 0 else None
def _parse_non_negative_float(value):
    if isinstance(value,bool) or not isinstance(value,(int,float,str)): return None
    if isinstance(value,str):
        value=value.strip()
        if not value:return None
    try: value=float(value)
    except (TypeError,ValueError): return None
    return value if math.isfinite(value) and value>=0 else None
def _parse_frame_rate(value):
    if isinstance(value,bool) or not isinstance(value,(int,float,str)): return None
    try:
        if isinstance(value,str) and '/' in value:
            parts=value.split('/')
            if len(parts)!=2:return None
            numerator=float(parts[0].strip()); denominator=float(parts[1].strip())
            if denominator==0:return None
            value=numerator/denominator
        else: value=float(value.strip()) if isinstance(value,str) else float(value)
    except (TypeError,ValueError,ZeroDivisionError): return None
    return value if math.isfinite(value) and value>0 else None
def _normalise_streams(root):
    streams = root.get("streams") if isinstance(root, dict) else None
    return tuple(item for item in streams if isinstance(item, dict)) if isinstance(streams, list) else ()
def _normalise_format(root):
    value = root.get("format") if isinstance(root, dict) else None
    return value if isinstance(value, dict) else {}
def _select_video_stream(streams):
    for stream in streams:
        if isinstance(stream, dict) and stream.get("codec_type") == "video": return stream
    return None
def _select_audio_stream(streams):
    for stream in streams:
        if isinstance(stream, dict) and stream.get("codec_type") == "audio": return stream
    return None
def _resolve_duration(format_data, video_stream, audio_stream):
    for source in (format_data, video_stream, audio_stream):
        value = _parse_non_negative_float(source.get("duration")) if source else None
        if value is not None: return value
    return None
def _resolve_bit_rate(format_data, video_stream, audio_stream):
    for source in (format_data, video_stream, audio_stream):
        value = _parse_positive_integer(source.get("bit_rate")) if source else None
        if value is not None: return value
    return None
def _resolve_frame_rate(video_stream):
    if not video_stream: return None
    for key in ("avg_frame_rate", "r_frame_rate"):
        value = _parse_frame_rate(video_stream.get(key))
        if value is not None: return value
    return None
def _is_metadata_complete(metadata):
    core = metadata.duration_seconds is not None and metadata.format_name is not None and metadata.bit_rate is not None
    video = all(value is not None for value in (metadata.width, metadata.height, metadata.video_codec, metadata.frame_rate))
    audio = all(value is not None for value in (metadata.audio_codec, metadata.audio_sample_rate, metadata.audio_channels))
    return bool(core and (video or audio))


def _first_non_none(results, field_name):
    """Return the first explicitly supplied metadata field in probe order."""
    for result in results:
        value = getattr(result.metadata, field_name)
        if value is not None:
            return value
    return None


def _merge_metadata(results):
    """Build a fresh metadata object from the first value for each field."""
    return MediaMetadata(
        duration_seconds=_first_non_none(results, "duration_seconds"),
        width=_first_non_none(results, "width"),
        height=_first_non_none(results, "height"),
        frame_rate=_first_non_none(results, "frame_rate"),
        video_codec=_first_non_none(results, "video_codec"),
        audio_codec=_first_non_none(results, "audio_codec"),
        audio_sample_rate=_first_non_none(results, "audio_sample_rate"),
        audio_channels=_first_non_none(results, "audio_channels"),
        bit_rate=_first_non_none(results, "bit_rate"),
        format_name=_first_non_none(results, "format_name"),
    )


def _failure_warning(probe, error):
    prefix = f"{probe.__class__.__name__} failed: {error.__class__.__name__}"
    message = str(error)
    return f"{prefix}: {message}" if message else prefix

@dataclass(frozen=True)
class MediaMetadata:
    duration_seconds: float | None = None
    width: int | None = None
    height: int | None = None
    frame_rate: float | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    audio_sample_rate: int | None = None
    audio_channels: int | None = None
    bit_rate: int | None = None
    format_name: str | None = None

@dataclass(frozen=True)
class MediaProbeResult:
    metadata: MediaMetadata
    probe_mode: str
    warnings: tuple[str, ...]
    metadata_complete: bool

@runtime_checkable
class MediaMetadataProbe(Protocol):
    def probe(self, path: str | Path) -> MediaProbeResult: ...

class MediaProbeError(RuntimeError): pass
class ProbeExecutableNotFoundError(MediaProbeError): pass
class ProbeTimeoutError(MediaProbeError): pass
class ProbeExecutionError(MediaProbeError): pass
class ProbeOutputError(MediaProbeError): pass
class FallbackMediaProbeError(MediaProbeError): pass

class FilesystemMetadataProbe:
    def probe(self, path: str | Path) -> MediaProbeResult:
        validate_local_file(path)
        return MediaProbeResult(MediaMetadata(), "filesystem", ("Technical stream metadata is unavailable from the filesystem probe.",), False)

class FFprobeMetadataProbe:
    def __init__(self, executable_path: str | Path | None = None, timeout_seconds: float = 15.0):
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be a positive finite number")
        self.executable_path = str(executable_path) if executable_path is not None else None
        self.timeout_seconds = float(timeout_seconds)
    def probe(self, path: str | Path) -> MediaProbeResult:
        source = validate_local_file(path)
        executable = self.executable_path or shutil.which("ffprobe")
        if not executable: raise ProbeExecutableNotFoundError("ffprobe executable was not available")
        args=[executable,"-v","error","-show_streams","-show_format","-of","json",str(source)]
        try: result=subprocess.run(args,shell=False,capture_output=True,text=True,timeout=self.timeout_seconds,check=False)
        except subprocess.TimeoutExpired as error: raise ProbeTimeoutError("ffprobe timed out") from error
        except FileNotFoundError as error: raise ProbeExecutableNotFoundError("ffprobe executable was not available") from error
        except OSError as error: raise ProbeExecutionError("ffprobe could not be executed") from error
        if result.returncode != 0:
            excerpt=(result.stderr or "").strip()[:200]
            raise ProbeExecutionError("ffprobe failed" + (f": {excerpt}" if excerpt else ""))
        if not result.stdout or not result.stdout.strip(): raise ProbeOutputError("ffprobe returned no JSON output")
        try: payload=json.loads(result.stdout)
        except (TypeError,json.JSONDecodeError) as error: raise ProbeOutputError("ffprobe returned invalid JSON") from error
        if not isinstance(payload,dict): raise ProbeOutputError("ffprobe JSON root must be an object")
        streams = _normalise_streams(payload); format_data = _normalise_format(payload)
        video = _select_video_stream(streams); audio = _select_audio_stream(streams)
        metadata = MediaMetadata(
            duration_seconds=_resolve_duration(format_data, video, audio),
            bit_rate=_resolve_bit_rate(format_data, video, audio),
            frame_rate=_resolve_frame_rate(video),
            width=_parse_positive_integer(video.get("width")) if video else None,
            height=_parse_positive_integer(video.get("height")) if video else None,
            video_codec=_parse_optional_string(video.get("codec_name")) if video else None,
            audio_codec=_parse_optional_string(audio.get("codec_name")) if audio else None,
            audio_sample_rate=_parse_positive_integer(audio.get("sample_rate")) if audio else None,
            audio_channels=_parse_positive_integer(audio.get("channels")) if audio else None,
            format_name=_parse_optional_string(format_data.get("format_name")),
        )
        return MediaProbeResult(metadata,"ffprobe",(),_is_metadata_complete(metadata))

class FallbackMediaMetadataProbe:
    def __init__(self, probes):
        if isinstance(probes, (str, bytes, dict)):
            raise TypeError("probes must be an iterable of metadata probes")
        try: configured = tuple(probes)
        except TypeError as error: raise TypeError("probes must be an iterable of metadata probes") from error
        if not configured: raise ValueError("at least one metadata probe is required")
        if any(not isinstance(probe, MediaMetadataProbe) for probe in configured):
            raise TypeError("all configured probes must implement MediaMetadataProbe")
        self._probes = configured
    @property
    def probes(self): return self._probes
    def probe(self, path: str | Path) -> MediaProbeResult:
        results = []
        warnings = []
        failures = []
        last_exception = None
        for probe in self._probes:
            try:
                result = probe.probe(path)
                _merge_metadata((result,))
                if not isinstance(result.warnings, tuple):
                    raise TypeError("child probe warnings must be a tuple")
                results.append(result)
                warnings.extend(result.warnings)
            except Exception as error:
                failure = _failure_warning(probe, error)
                warnings.append(failure)
                failures.append(failure)
                last_exception = error
        if not results:
            message = "All metadata probes failed: " + "; ".join(failures)
            raise FallbackMediaProbeError(message) from last_exception
        metadata = _merge_metadata(results)
        return MediaProbeResult(
            metadata=metadata,
            probe_mode="fallback",
            warnings=tuple(warnings),
            metadata_complete=_is_metadata_complete(metadata),
        )
