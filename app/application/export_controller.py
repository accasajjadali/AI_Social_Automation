"""Qt-free export-request validation; planning only, never rendering or queueing."""
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL
from app.domain.editing.exports import PRESETS, ExportRequest, OverwritePolicy, plan_export

@dataclass(frozen=True)
class ExportControllerState:
    project_id: str | None; profiles: tuple[str, ...]; can_plan: bool; message: str = ""

@dataclass(frozen=True)
class ExportPlanResult:
    state: ExportControllerState; plan: object | None; message: str = ""
@dataclass(frozen=True)
class RenderJobRequest:
    id: str; project_id: str; export_plan: object

class ExportController:
    def __init__(self, project_session): self.project_session=project_session
    def refresh(self):
        project=self.project_session.current_project
        return ExportControllerState(None if project is None else project.id,tuple(PRESETS),project is not None)
    def plan(self, profile_key, destination, overwrite=OverwritePolicy.FAIL):
        state=self.refresh()
        if not state.can_plan:return ExportPlanResult(state,None,"Open a project before planning an export.")
        if profile_key not in PRESETS:return ExportPlanResult(state,None,"Export profile is unavailable.")
        if not isinstance(destination,(str,Path)) or not str(destination).strip():return ExportPlanResult(state,None,"Export destination is required.")
        try: request=ExportRequest(PRESETS[profile_key],Path(destination),OverwritePolicy(overwrite));return ExportPlanResult(state,plan_export(request))
        except (OSError,ValueError) as error:return ExportPlanResult(state,None,str(error))
    def create_render_job(self, profile_key, destination, overwrite=OverwritePolicy.FAIL):
        result=self.plan(profile_key,destination,overwrite)
        if result.plan is None:return result,None
        job_id=str(uuid5(NAMESPACE_URL,f"{result.state.project_id}:{result.plan.final_path}:{result.plan.request.profile.name}"))
        return result,RenderJobRequest(job_id,result.state.project_id,result.plan)
    def submit(self, queue, profile_key, destination, overwrite=OverwritePolicy.FAIL):
        result,request=self.create_render_job(profile_key,destination,overwrite)
        if request is None:return result,None,False
        try: job,created=queue.submit(request);return result,job,created
        except Exception as error:return ExportPlanResult(result.state,result.plan,f"Could not queue export: {error}"),None,False
