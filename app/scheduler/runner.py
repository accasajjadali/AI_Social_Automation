import time
class SchedulerRunner:
 def __init__(self,service,settings):self.service,self.settings=service,settings
 def run_once(self):return self.service.process_due(1)
 def run_batch(self,limit=None):return self.service.process_due(limit or self.settings.scheduler_batch_size)
 def run(self):
  try:
   while True:self.run_batch();time.sleep(self.settings.scheduler_poll_interval_seconds)
  except KeyboardInterrupt:return
