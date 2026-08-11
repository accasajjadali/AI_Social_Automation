from pathlib import Path
from hashlib import sha256
import pytest

from app.application.folder_renderer import FolderRenderError, FolderRenderService
from app.domain.editing.executor import RenderCancelledError, RenderExecutionError, RenderResult
from app.media.probes import MediaMetadata, MediaProbeResult
import os, subprocess
from app.application.render_tools import RenderToolResolver
from app.application.short_form_edit_plans import ShortFormEditPlanBuilder, ShortFormEditOptions
from app.application.moment_analysis import ClipProposal
from app.database.models import MediaAsset
from app.domain.editing.executor import RenderExecutor
from app.media.probes import FFprobeMetadataProbe


class _Tools: ffmpeg = "ffmpeg"; ffmpeg_version = "fixture"
class _Plan:
    workspace_id="workspace"; mapping_id="mapping"; source_file_id="source"; source_fingerprint="fingerprint"
    class preset: width=320; height=240; video_bitrate=1
    class project:
        id="plan"
        class timeline: frame_rate=__import__('app.domain.editing',fromlist=['FrameRate']).FrameRate(30); tracks=()
class _Routing:
    def __init__(self): self.outputs=[]
    def list_outputs(self,w,m): return tuple(item for item in self.outputs if item.workspace_id==w and item.mapping_id==m)
    def create_output(self,item): self.outputs.append(item); return item
class _Probe:
    def __init__(self,valid=True): self.valid=valid
    def probe(self,path): return MediaProbeResult(MediaMetadata(duration_seconds=1,video_codec="h264") if self.valid else MediaMetadata(),"fake",(),self.valid)
class _Executor:
    def __init__(self,error=None): self.error=error
    def execute(self,command,**kwargs):
        if self.error: raise self.error
        command.output_path.parent.mkdir(parents=True,exist_ok=True); command.output_path.write_bytes(b"rendered")
        return RenderResult(command.output_path,0)

def test_success_is_mapping_scoped_idempotent_and_hashed(tmp_path):
    routing=_Routing(); service=FolderRenderService(routing,_Executor(),_Probe(),_Tools(),tmp_path)
    first=service.render(_Plan()); second=service.render(_Plan())
    assert first is second and first.state=="rendered" and Path(first.output_path).read_bytes()==b"rendered"
    assert first.output_hash==sha256(b"rendered").hexdigest() and Path(first.output_path).parent.name=="mapping"

@pytest.mark.parametrize("error",[RenderExecutionError("raw"),RenderCancelledError("raw")])
def test_failures_are_sanitized_and_cleanup_partial(tmp_path,error):
    service=FolderRenderService(_Routing(),_Executor(error),_Probe(),_Tools(),tmp_path)
    with pytest.raises(FolderRenderError,match="did not complete safely"):
        service.render(_Plan())
    assert not list(tmp_path.rglob("*.mp4"))

def test_invalid_probe_does_not_create_output(tmp_path):
    routing=_Routing(); service=FolderRenderService(routing,_Executor(),_Probe(False),_Tools(),tmp_path)
    with pytest.raises(FolderRenderError): service.render(_Plan())
    assert routing.outputs==[] and not list(tmp_path.rglob("*.mp4"))

def test_real_local_ffmpeg_render_and_ffprobe(tmp_path):
    if not (os.environ.get("AI_MEDIA_STUDIO_FFMPEG_PATH") and os.environ.get("AI_MEDIA_STUDIO_FFPROBE_PATH")):
        pytest.skip("process-local FFmpeg test configuration is required")
    tools=RenderToolResolver().resolve(); source=tmp_path/'source.mp4'; original=b''
    subprocess.run((tools.ffmpeg,'-y','-f','lavfi','-i','color=c=blue:s=320x240:d=1','-c:v','libx264',str(source)),shell=False,check=True,capture_output=True)
    original=source.read_bytes()
    proposal=ClipProposal('proposal',0,1,1,(('fixture',1),),('fixture',),'fixture','fixture',(),1)
    asset=MediaAsset(id='asset',workspace_id='workspace',media_type='video',source_path=str(source),canonical_path=str(source),filename='source.mp4',extension='.mp4',file_size_bytes=len(original),content_hash='source')
    plan=ShortFormEditPlanBuilder().build(workspace_id='workspace',mapping_id='mapping',source_file_id='source',source_fingerprint='fp',proposal=proposal,media_asset=asset,options=ShortFormEditOptions('youtube_shorts'))
    routing=_Routing(); output=FolderRenderService(routing,RenderExecutor(),FFprobeMetadataProbe(tools.ffprobe),tools,tmp_path/'outputs').render(plan,timeout_seconds=30)
    metadata=FFprobeMetadataProbe(tools.ffprobe).probe(output.output_path).metadata
    assert source.read_bytes()==original and metadata.video_codec and metadata.width==1080 and metadata.height==1920 and output.output_hash
    assert not list((tmp_path/'outputs').rglob('.render-*'))
