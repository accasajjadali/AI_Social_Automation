from pathlib import Path
from app.application.import_presenter import ImportPresenter, progress_text
from app.application.imports import BatchImportState, ImportItemState, ImportStatus
class Signal:
 def __init__(self):self.callbacks=[]
 def connect(self,callback):self.callbacks.append(callback)
 def emit(self,value=None):
  for callback in self.callbacks: callback(value)
class Worker:
 def __init__(self):self.state_changed=Signal();self.completed=Signal();self.failed=Signal();self.finished=Signal();self.started=0;self.cancelled=0
 def start(self):self.started+=1
 def cancel(self):self.cancelled+=1
def test_picker_cancel_and_active_guard_do_not_start_duplicate_workers():
 created=[]; presenter=ImportPresenter(lambda:(),lambda paths:created.append(paths)); assert not presenter.choose_and_start() and not created
 worker=Worker(); presenter=ImportPresenter(lambda:["a.mp4"],lambda paths:worker); assert presenter.choose_and_start() and not presenter.choose_and_start(); presenter.cancel(); assert worker.started==1 and worker.cancelled==1
def test_presenter_forwards_completion_and_progress_without_qt():
 completed=[];worker=Worker();presenter=ImportPresenter(lambda:[Path("a.mp4")],lambda paths:worker,on_completed=completed.append);presenter.choose_and_start()
 state=BatchImportState((ImportItemState(Path("a.mp4"),ImportStatus.IMPORTED),),ImportStatus.COMPLETED);worker.completed.emit(state);worker.finished.emit()
 assert completed==[state] and not presenter.active and "1/1" in progress_text(state)
