from pathlib import Path
from app.application.composition import ProjectSession
from app.application.subtitle_panel import SubtitlePanelController
from app.domain.editing import Project, Timeline, Track, TrackType
from app.domain.editing.subtitles import SubtitleTrack

class Repository:
    def __init__(self): self.track=SubtitleTrack(())
    def load_subtitles(self, track): return self.track
    def save_subtitles(self, track, subtitles): self.track=subtitles
def _controller():
    project=Project("Film",Timeline(24,0,(Track("Sub",TrackType.SUBTITLE,(),"subtitle"),)),"project")
    return SubtitlePanelController(ProjectSession(project),Repository())
def test_subtitle_srt_replace_import_and_export_are_exact_and_utf8(tmp_path):
    controller=_controller(); source=tmp_path/"in.srt"; source.write_text("1\n00:00:00,333 --> 00:00:00,666\nHello\n\n",encoding="utf-8")
    assert controller.replace_from_srt(source).selected_cue_id=="subtitle:0"
    output=tmp_path/"out.srt"; assert controller.export_srt(output)=="" and "00:00:00,333" in output.read_text(encoding="utf-8")
def test_subtitle_srt_import_failure_preserves_persisted_cues(tmp_path):
    controller=_controller(); bad=tmp_path/"bad.srt"; bad.write_text("invalid",encoding="utf-8")
    assert "Could not import subtitles:" in controller.replace_from_srt(bad).message and controller.refresh().cues==()

def test_subtitle_replace_undo_redo_persist_exact_tracks(tmp_path):
    controller=_controller();source=tmp_path/"in.srt";source.write_text("1\n00:00:00,333 --> 00:00:00,666\nCue\n",encoding="utf-8")
    controller.replace_from_srt(source);assert controller.undo().cues==()
    assert controller.redo().cues[0].start=="333/1000"
