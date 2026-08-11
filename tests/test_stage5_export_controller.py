from app.application.composition import ProjectSession
from app.application.export_controller import ExportController
from app.domain.editing import Project, Timeline
from app.application.render_queue import RenderQueueService
from app.application.render_queue import RenderWorkerController

def test_export_controller_requires_project_and_validates_profile_destination(tmp_path):
    controller=ExportController(ProjectSession());assert "Open a project" in controller.plan("tiktok",tmp_path/"out").message
    controller.project_session.current_project=Project("Film",Timeline(24,0),"project")
    assert "profile" in controller.plan("missing",tmp_path/"out").message and "destination" in controller.plan("tiktok"," ").message
def test_export_controller_creates_exact_domain_plan_without_rendering(tmp_path):
    controller=ExportController(ProjectSession(Project("Film",Timeline(24,0),"project")))
    result=controller.plan("tiktok",tmp_path/"render")
    assert result.plan is not None and result.plan.final_path.suffix==".mp4" and result.plan.request.profile.fps.numerator==30
def test_export_controller_creates_deterministic_queue_ready_job_only_after_validation(tmp_path):
    controller=ExportController(ProjectSession(Project("Film",Timeline(24,0),"project")))
    result,first=controller.create_render_job("tiktok",tmp_path/"out");_,second=controller.create_render_job("tiktok",tmp_path/"out")
    assert first is not None and first.id==second.id and first.project_id=="project"
    result,job=controller.create_render_job("missing",tmp_path/"out");assert job is None and result.message
def test_export_submission_is_once_queue_ready_and_never_executes(tmp_path):
    class Repository:
        def __init__(self):self.items={}
        def get(self,id):return self.items.get(id)
        def save(self,item):self.items[item.id]=item
        def list(self):return tuple(self.items.values())
    controller=ExportController(ProjectSession(Project("Film",Timeline(24,0),"project")));queue=RenderQueueService(Repository())
    result,job,created=controller.submit(queue,"tiktok",tmp_path/"output with spaces")
    assert created and job.status=="queued" and len(queue.list())==1
    _,repeat,created=controller.submit(queue,"tiktok",tmp_path/"output with spaces");assert not created and repeat.id==job.id

def test_render_queue_state_machine_launches_once_and_ignores_stale_callbacks(tmp_path):
    class Repository:
        def __init__(self):self.items={}
        def get(self,id):return self.items.get(id)
        def save(self,item):self.items[item.id]=item
        def list(self):return tuple(self.items.values())
    queue=RenderQueueService(Repository());controller=ExportController(ProjectSession(Project("Film",Timeline(24,0),"p")));_,job,_=controller.submit(queue,"tiktok",tmp_path/"out")
    launched=[];running,started=queue.start_next(lambda item:launched.append(item.id));assert started and launched==[job.id]
    assert not queue.start_next(lambda item:launched.append(item.id))[1]
    assert queue.progress(job.id,50).progress==50 and queue.progress(job.id,10).progress==50
    assert queue.complete(job.id).status=="completed" and queue.complete(job.id).status=="completed"

def test_render_worker_controller_cancels_matching_fake_worker_and_retries_terminal_job(tmp_path):
    class Repository:
        def __init__(self):self.items={}
        def get(self,id):return self.items.get(id)
        def save(self,item):self.items[item.id]=item
        def list(self):return tuple(self.items.values())
    queue=RenderQueueService(Repository());controller=ExportController(ProjectSession(Project("Film",Timeline(24,0),"p")));_,job,_=controller.submit(queue,"tiktok",tmp_path/"out")
    class Worker:
        def __init__(self):self.cancelled=False
        def cancel(self):self.cancelled=True
    worker=Worker();workers=RenderWorkerController(queue);workers.start_next(lambda job,*callbacks:worker)
    assert workers.cancel(job.id).status=="cancelled" and worker.cancelled
    assert queue.retry(job.id).status=="queued" and workers.cancel(job.id).status=="cancelled"
