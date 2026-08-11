"""Safe, injectable execution infrastructure for planned FFmpeg commands."""
from dataclasses import dataclass
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
from typing import Callable, Protocol

from app.domain.editing.ffmpeg import FFmpegCommand


class RenderExecutionError(Exception): pass
class RenderTimeoutError(RenderExecutionError): pass
class RenderCancelledError(RenderExecutionError): pass


@dataclass(frozen=True)
class RenderResult:
    output_path: Path
    return_code: int
    progress: tuple[float, ...] = ()


class ProcessRunner(Protocol):
    def __call__(self, arguments: tuple[str, ...], *, timeout: float | None) -> tuple[int, str, str]: ...


def _run_process(arguments: tuple[str, ...], *, timeout: float | None) -> tuple[int, str, str]:
    completed = subprocess.run(arguments, shell=False, capture_output=True, text=True, timeout=timeout, check=False)
    return completed.returncode, completed.stdout, completed.stderr


def _progress(text: str) -> tuple[float, ...]:
    values: list[float] = []
    for line in text.splitlines():
        if line.startswith("out_time_ms="):
            try: values.append(int(line.partition("=")[2]) / 1_000_000)
            except ValueError: pass
    return tuple(values)


class RenderExecutor:
    def __init__(self, runner: ProcessRunner = _run_process) -> None:
        if not callable(runner): raise TypeError("runner must be callable")
        self._runner = runner

    def execute(self, command: FFmpegCommand, *, timeout: float | None = None, cancelled: Callable[[], bool] | None = None) -> RenderResult:
        if cancelled and cancelled(): raise RenderCancelledError("render cancelled before execution")
        destination = command.output_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(prefix=".render-", suffix=destination.suffix, dir=destination.parent)
        os.close(fd)
        temporary = Path(temporary_name)
        # The executor owns this freshly-created partial file.  FFmpeg must be
        # allowed to replace it even when the caller correctly protects the
        # final destination with ``-n``.
        arguments = tuple("-y" if item == "-n" else str(temporary) if item == str(destination) else item for item in command.arguments)
        try:
            try: code, stdout, stderr = self._runner(arguments, timeout=timeout)
            except subprocess.TimeoutExpired as exc: raise RenderTimeoutError("render timed out") from exc
            if cancelled and cancelled(): raise RenderCancelledError("render cancelled")
            if code != 0: raise RenderExecutionError(f"FFmpeg exited with status {code}")
            if not temporary.exists(): raise RenderExecutionError("FFmpeg did not create output")
            if destination.exists() and not command.overwrite: raise RenderExecutionError("output already exists")
            os.replace(temporary, destination)
            return RenderResult(destination, code, _progress(stdout + "\n" + stderr))
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
