"""Mapping-isolated local render service; no scheduling or publishing behavior."""
from __future__ import annotations
from hashlib import sha256
from pathlib import Path
from app.application.folder_routing import DerivedFolderOutput
from app.domain.editing.ffmpeg import build_ffmpeg_command
from app.domain.editing.render import timeline_to_render_graph
from app.domain.editing.executor import RenderExecutionError, RenderCancelledError

class FolderRenderError(ValueError): pass
class FolderRenderService:
 def __init__(self,routing,executor,probe,tools,output_root,attempts=None): self.routing=routing;self.executor=executor;self.probe=probe;self.tools=tools;self.output_root=Path(output_root).resolve();self.attempts=attempts
 def render(self,plan,run_id=None,timeout_seconds=600,cancelled=None):
  identity=sha256(f'{plan.workspace_id}|{plan.mapping_id}|{plan.source_file_id}|{plan.source_fingerprint}|{plan.project.id}'.encode()).hexdigest()[:32]
  prior=next((item for item in self.routing.list_outputs(plan.workspace_id,plan.mapping_id) if item.id==identity and item.state=='rendered'),None)
  if prior:return prior
  attempt=None
  if self.attempts: attempt,_=self.attempts.start(plan.workspace_id,plan.mapping_id,plan.source_file_id,plan.project.id,plan.source_fingerprint,run_id,None,self.tools.ffmpeg_version)
  destination=self.output_root/plan.workspace_id/plan.mapping_id/f'{identity}.mp4';destination.parent.mkdir(parents=True,exist_ok=True)
  if destination.exists(): raise FolderRenderError('Managed render destination already exists.')
  command=build_ffmpeg_command(timeline_to_render_graph(plan.project.timeline,width=plan.preset.width,height=plan.preset.height),destination,executable=self.tools.ffmpeg,bitrate=plan.preset.video_bitrate)
  try:
   if attempt:self.attempts.transition(attempt.id,'running')
   result=self.executor.execute(command,timeout=timeout_seconds,cancelled=cancelled); metadata=self.probe.probe(result.output_path).metadata
   if not metadata.video_codec or not metadata.duration_seconds: raise FolderRenderError('Rendered output could not be verified.')
   output=DerivedFolderOutput(identity,plan.workspace_id,plan.mapping_id,plan.source_file_id,str(result.output_path),sha256(result.output_path.read_bytes()).hexdigest(),'rendered')
   stored=self.routing.create_output(output)
   if attempt:self.attempts.transition(attempt.id,'completed',final_path=stored.output_path,output_hash=stored.output_hash)
   return stored
  except (RenderExecutionError,RenderCancelledError,OSError,FolderRenderError) as error:
   destination.unlink(missing_ok=True)
   if attempt:self.attempts.transition(attempt.id,'cancelled' if isinstance(error,RenderCancelledError) else 'failed',safe_error_code='render_failed')
   raise FolderRenderError('Rendering did not complete safely.') from error
