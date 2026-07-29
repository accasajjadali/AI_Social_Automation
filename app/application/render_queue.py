"""Qt-free persistence boundary for queued render jobs; no renderer execution."""
from dataclasses import dataclass
from datetime import datetime, timezone

@dataclass(frozen=True)
class QueuedRenderJob:
    id: str; project_id: str; export_plan: object; status: str = "queued"; created_at: datetime | None = None; progress: int = 0; error: str | None = None

class RenderQueueService:
    def __init__(self, repository): self.repository=repository;self._observers=[];self._accepting=True
    def subscribe(self, callback):
        if callback not in self._observers:self._observers.append(callback)
        return lambda: self._observers.remove(callback) if callback in self._observers else None
    def _notify(self):
        for callback in tuple(self._observers): callback()
    def submit(self, request):
        if not self._accepting: raise RuntimeError("Render queue is shutting down.")
        existing=self.repository.get(request.id)
        if existing is not None:return existing,False
        job=QueuedRenderJob(request.id,request.project_id,request.export_plan,"queued",datetime.now(timezone.utc))
        self.repository.save(job);self._notify();return job,True
    def list(self): return tuple(self.repository.list())
    def start_next(self, launch):
        active=next((job for job in self.list() if job.status=="running"),None)
        if active:return active,False
        job=next((job for job in self.list() if job.status=="queued"),None)
        if job is None:return None,False
        from dataclasses import replace
        running=replace(job,status="running");self.repository.save(running);self._notify();launch(running);return running,True
    def progress(self, job_id, value):
        from dataclasses import replace
        job=self.repository.get(job_id)
        if job is None or job.status!="running" or not isinstance(value,int) or value<job.progress or value>100:return job
        job=replace(job,progress=value);self.repository.save(job);self._notify();return job
    def complete(self, job_id): return self._terminal(job_id,"completed")
    def fail(self, job_id, error): return self._terminal(job_id,"failed",str(error))
    def cancel(self, job_id): return self._terminal(job_id,"cancelled")
    def _terminal(self,job_id,status,error=None):
        from dataclasses import replace
        job=self.repository.get(job_id)
        if job is None or job.status in {"completed","failed","cancelled"}:return job
        job=replace(job,status=status,progress=100 if status=="completed" else job.progress,error=error);self.repository.save(job);self._notify();return job
    def retry(self,job_id):
        from dataclasses import replace
        job=self.repository.get(job_id)
        if job is None or job.status not in {"failed","cancelled"}:return job
        job=replace(job,status="queued",progress=0,error=None);self.repository.save(job);self._notify();return job
    def shutdown(self):
        """Stop accepting work and locally cancel work not yet terminal."""
        if not self._accepting:return False
        self._accepting=False
        for job in self.list():
            if job.status in {"queued", "running"}: self._terminal(job.id, "cancelled", "Application shutdown")
        return True

class RenderWorkerController:
    """Injectable worker orchestration; factories are responsible for no UI blocking."""
    def __init__(self, queue): self.queue=queue;self.workers={}
    def start_next(self, factory):
        def launch(job):
            self.workers[job.id]=factory(job,lambda value:self.progress(job.id,value),lambda:self.complete(job.id),lambda error:self.fail(job.id,error))
        return self.queue.start_next(launch)
    def progress(self,job_id,value): return self.queue.progress(job_id,value)
    def complete(self,job_id):
        job=self.queue.complete(job_id);self.workers.pop(job_id,None);return job
    def fail(self,job_id,error):
        job=self.queue.fail(job_id,error);self.workers.pop(job_id,None);return job
    def cancel(self,job_id):
        worker=self.workers.get(job_id)
        if worker is not None and hasattr(worker,"cancel"):worker.cancel()
        job=self.queue.cancel(job_id);self.workers.pop(job_id,None);return job
    def shutdown(self):
        for job_id in tuple(self.workers): self.cancel(job_id)
        return self.queue.shutdown()
