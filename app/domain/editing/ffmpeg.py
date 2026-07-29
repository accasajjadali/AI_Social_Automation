"""Pure FFmpeg argument planning from renderer-independent graphs."""
from dataclasses import dataclass
from pathlib import Path

from app.domain.editing.render import ClipNode, InputMediaNode, OutputNode, RenderGraph, RenderGraphValidationError, validate_render_graph


class FFmpegPlanningError(Exception):
    """Raised when a graph cannot be translated into a safe FFmpeg plan."""


@dataclass(frozen=True)
class FFmpegCommand:
    arguments: tuple[str, ...]
    output_path: Path
    overwrite: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "arguments", tuple(str(arg) for arg in self.arguments))
        object.__setattr__(self, "output_path", Path(self.output_path))


def build_ffmpeg_command(graph: RenderGraph, output_path: Path | str, *, executable: str = "ffmpeg", overwrite: bool = False, bitrate: int = 8_000_000) -> FFmpegCommand:
    """Build an argument sequence only; this function never executes a process."""
    try:
        validate_render_graph(graph)
    except RenderGraphValidationError as exc:
        raise FFmpegPlanningError(str(exc)) from exc
    if not isinstance(bitrate, int) or isinstance(bitrate, bool) or bitrate <= 0:
        raise FFmpegPlanningError("bitrate must be a positive integer")
    output = Path(output_path)
    if not str(output).strip():
        raise FFmpegPlanningError("output path is required")
    inputs = sorted((node for node in graph.nodes if isinstance(node, InputMediaNode)), key=lambda node: node.id)
    clips = sorted((node for node in graph.nodes if isinstance(node, ClipNode)), key=lambda node: node.id)
    destination = next(node for node in graph.nodes if isinstance(node, OutputNode))
    args = [executable, "-y" if overwrite else "-n"]
    for node in inputs:
        args.extend(("-i", str(node.path)))
    filters: list[str] = []
    for index, node in enumerate(clips):
        input_index = next(i for i, source in enumerate(inputs) if source.id == node.dependencies[0])
        filters.append(f"[{input_index}:v]trim=start={float(node.source_in):g}:end={float(node.source_out):g},setpts=PTS-STARTPTS+{float(node.timeline_start):g}/TB[v{index}]")
    if filters:
        args.extend(("-filter_complex", ";".join(filters), "-map", "[v0]"))
    args.extend(("-s", f"{destination.width}x{destination.height}", "-r", str(destination.frame_rate), "-b:v", str(bitrate), "-c:v", "libx264", "-c:a", "aac", str(output)))
    return FFmpegCommand(tuple(args), output, overwrite)
