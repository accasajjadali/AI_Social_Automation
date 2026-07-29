from pathlib import Path
from fractions import Fraction

import pytest

from app.database.models import MediaAsset
from app.domain.editing import (
    Clip, EditingPlan, EditingRecommendation, ExportRequest, FrameRate, MediaReference,
    OverwritePolicy, SubtitleCue, SubtitleTrack, TimeValue, Timeline, Track, TrackType,
    add_track, apply_editing_plan, build_ffmpeg_command, duplicate_clip, format_srt,
    insert_clip, insert_gap, lift_clip, parse_srt, plan_export, ripple_delete,
    timeline_to_render_graph, track_gaps, validate_timeline,
)
from app.domain.editing.executor import RenderExecutor, RenderExecutionError


def _clip(identifier, start, end=2):
    return Clip(MediaReference(MediaAsset(id=identifier, workspace_id="workspace")), start, 0, end, identifier)


def _track(*clips): return Track("Video", TrackType.VIDEO, clips, "video")


def test_higher_level_operations_are_immutable_and_exact():
    source = _track(_clip("a", 0), _clip("b", 3))
    assert ripple_delete(source, "a").clips[0].timeline_start == 1
    assert lift_clip(source, "a").clips[0].timeline_start == 3
    inserted = insert_clip(source, _clip("new", 3, 1))
    assert next(clip for clip in inserted.clips if clip.id == "b").timeline_start == 4
    assert duplicate_clip(source, "a", 5, "copy").clips[-1].id == "copy"
    assert track_gaps(source) == ((TimeValue(2), TimeValue(1)),)
    assert next(clip for clip in insert_gap(source, 3, Fraction(1, 2)).clips if clip.id == "b").timeline_start == TimeValue(Fraction(7, 2))
    assert source.clips[1].timeline_start == 3


def test_structural_validation_and_render_graph_and_ffmpeg_plan_are_deterministic(tmp_path):
    track = _track(_clip("a", 0))
    timeline = Timeline(24, 0, (track,))
    assert "timeline duration is stale" in validate_timeline(timeline)
    timeline = add_track(Timeline(24, 0), track)
    graph = timeline_to_render_graph(timeline)
    assert graph.output_id == "output" and graph.ordered_nodes == tuple(sorted(graph.nodes, key=lambda node: node.id))
    plan = build_ffmpeg_command(graph, tmp_path / "out.mp4")
    assert isinstance(plan.arguments, tuple) and "-i" in plan.arguments and "-filter_complex" in plan.arguments


def test_render_executor_uses_fake_process_and_atomic_output(tmp_path):
    destination = tmp_path / "final.mp4"
    def runner(args, *, timeout):
        Path(args[-1]).write_bytes(b"rendered")
        return 0, "out_time_ms=1000000", ""
    from app.domain.editing.ffmpeg import FFmpegCommand
    result = RenderExecutor(runner).execute(FFmpegCommand(("ffmpeg", str(destination)), destination))
    assert result.output_path == destination and destination.read_bytes() == b"rendered" and result.progress == (1.0,)


def test_subtitles_ai_and_export_planning_are_local_and_deterministic(tmp_path):
    track = SubtitleTrack((SubtitleCue(0, 1, "Hello"),))
    assert parse_srt(format_srt(track)).cues[0].text == "Hello"
    timeline = add_track(Timeline(24, 0), _track(_clip("a", 0)))
    edited = apply_editing_plan(timeline, EditingPlan((EditingRecommendation("remove_clip", "video", "a"),)))
    assert edited.tracks[0].clips == ()
    request = ExportRequest(__import__("app.domain.editing", fromlist=["PRESETS"]).PRESETS["tiktok"], tmp_path / "clip", OverwritePolicy.FAIL)
    assert plan_export(request).final_path.suffix == ".mp4"
