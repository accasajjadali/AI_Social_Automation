"""Immutable renderer-independent render graph construction."""
from dataclasses import dataclass
from pathlib import Path

from app.domain.editing.models import Timeline, TrackType
from app.domain.editing.time import FrameRate, TimeValue


class RenderGraphError(Exception):
    """Base render-graph error."""


class RenderGraphValidationError(RenderGraphError):
    """Raised for invalid graph dependencies or duplicate identifiers."""


@dataclass(frozen=True)
class RenderNode:
    id: str
    dependencies: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise RenderGraphValidationError("node id must be non-empty")
        object.__setattr__(self, "dependencies", tuple(self.dependencies))


@dataclass(frozen=True)
class InputMediaNode(RenderNode):
    path: Path = Path()

    def __post_init__(self) -> None:
        super().__post_init__()
        object.__setattr__(self, "path", Path(self.path))


@dataclass(frozen=True)
class ClipNode(RenderNode):
    source_in: TimeValue = TimeValue()
    source_out: TimeValue = TimeValue(1)
    timeline_start: TimeValue = TimeValue()

    def __post_init__(self) -> None:
        super().__post_init__()
        for field in ("source_in", "source_out", "timeline_start"):
            object.__setattr__(self, field, TimeValue(getattr(self, field)))
        if self.source_in < 0 or self.source_out <= self.source_in or self.timeline_start < 0:
            raise RenderGraphValidationError("invalid clip node timing")


@dataclass(frozen=True)
class CompositionNode(RenderNode):
    track_type: TrackType = TrackType.VIDEO


@dataclass(frozen=True)
class OutputNode(RenderNode):
    width: int = 1920
    height: int = 1080
    frame_rate: FrameRate = FrameRate(24)

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.width <= 0 or self.height <= 0:
            raise RenderGraphValidationError("output dimensions must be positive")
        object.__setattr__(self, "frame_rate", FrameRate.from_value(self.frame_rate))


@dataclass(frozen=True)
class RenderGraph:
    nodes: tuple[RenderNode, ...]
    output_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "nodes", tuple(self.nodes))
        validate_render_graph(self)

    @property
    def ordered_nodes(self) -> tuple[RenderNode, ...]:
        return tuple(sorted(self.nodes, key=lambda node: node.id))


def validate_render_graph(graph: RenderGraph) -> None:
    identifiers = [node.id for node in graph.nodes]
    if len(set(identifiers)) != len(identifiers):
        raise RenderGraphValidationError("duplicate render node identifiers")
    available = set(identifiers)
    if graph.output_id not in available:
        raise RenderGraphValidationError("output node is missing")
    for node in graph.nodes:
        if any(dep not in available for dep in node.dependencies):
            raise RenderGraphValidationError(f"node {node.id} has a missing dependency")
    output = next(node for node in graph.nodes if node.id == graph.output_id)
    if not isinstance(output, OutputNode):
        raise RenderGraphValidationError("output_id must identify an OutputNode")


def timeline_to_render_graph(timeline: Timeline, *, width: int = 1920, height: int = 1080) -> RenderGraph:
    nodes: list[RenderNode] = []
    track_nodes: list[str] = []
    for track in timeline.tracks:
        clip_ids: list[str] = []
        for clip in track.clips:
            media_id = f"media:{clip.media.asset.id}"
            if not any(node.id == media_id for node in nodes):
                nodes.append(InputMediaNode(media_id, (), Path(clip.media.asset.source_path or clip.media.asset.filename or clip.media.asset.id)))
            clip_id = f"clip:{track.id}:{clip.id}"
            nodes.append(ClipNode(clip_id, (media_id,), clip.source_in, clip.source_out, clip.timeline_start))
            clip_ids.append(clip_id)
        composition_id = f"track:{track.id}"
        nodes.append(CompositionNode(composition_id, tuple(clip_ids), track.track_type))
        track_nodes.append(composition_id)
    output = OutputNode("output", tuple(track_nodes), width, height, timeline.frame_rate)
    nodes.append(output)
    return RenderGraph(tuple(nodes), output.id)
