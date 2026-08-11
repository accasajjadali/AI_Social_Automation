import json,time,uuid
from app.workers.context import WorkerContext
class LocalWorker:
 def __init__(self,queue,registry,services,worker_id=None):self.queue,self.registry,self.services,self.worker_id=queue,registry,services,worker_id or f"worker-{uuid.uuid4().hex[:8]}"
 def run_once(self):
  self.queue.promote_retries();item=self.queue.jobs.claim(self.worker_id,__import__('datetime').datetime.now(__import__('datetime').timezone.utc))
  if not item:return None
  try:
   result=self.registry.get(item.job_type)(WorkerContext(self.worker_id,self.services),item,json.loads(item.payload_json));self.queue.complete(item,result);self.services.audit.record("job.completed",item.id,{},workspace_id=item.workspace_id,project_id=item.project_id);return item
  except Exception as error:
   self.queue.fail(item,error,"permanent" in str(error).lower());return item
 def run_batch(self,limit):return [job for _ in range(limit) if (job:=self.run_once())]
 def run(self,poll_interval,max_jobs=None):
  count=0
  try:
   while max_jobs is None or count<max_jobs:
    if self.run_once():count+=1
    else:time.sleep(poll_interval)
  except KeyboardInterrupt:return count
