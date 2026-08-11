from app.application.render_tools import RenderToolResolver
from app.application.folder_renderer import FolderRenderError
from app.domain.editing.executor import RenderExecutionError, RenderCancelledError
import pytest
def test_environment_tool_configuration_is_validated(monkeypatch):
 class R: returncode=0; stdout='ffmpeg version fixture\n'
 def run(args,**kwargs):
  r=R();r.stdout=f'{args[0].split("/")[-1].split(".")[0]} version fixture\n';assert kwargs['shell'] is False;return r
 monkeypatch.setattr('app.application.render_tools.subprocess.run',run)
 tools=RenderToolResolver().resolve('C:/ffmpeg.exe','C:/ffprobe.exe')
 assert tools.ffmpeg.endswith('ffmpeg.exe') and tools.ffprobe.endswith('ffprobe.exe')

def test_render_errors_are_sanitized_and_partial_is_removed(tmp_path):
    class Tools: ffmpeg='ffmpeg'; ffmpeg_version='fixture'
    class Routing:
        def list_outputs(self,*_): return ()
    class Executor:
        def execute(self,command,**_):
            command.output_path.write_bytes(b'partial'); raise RenderExecutionError('raw command and local path')
    class Probe: pass
    class Plan:
        workspace_id='workspace';mapping_id='mapping';source_file_id='source';source_fingerprint='fp'
        class Preset: width=1;height=1;video_bitrate=1
        preset=Preset()
        class Project:
            id='plan';
            class Timeline: frame_rate=__import__('app.domain.editing',fromlist=['FrameRate']).FrameRate(30);tracks=()
            timeline=Timeline()
        project=Project()
    from app.application.folder_renderer import FolderRenderService
    with pytest.raises(FolderRenderError,match='did not complete safely'):
        FolderRenderService(Routing(),Executor(),Probe(),Tools(),tmp_path).render(Plan())
    assert not list(tmp_path.rglob('*.mp4'))
