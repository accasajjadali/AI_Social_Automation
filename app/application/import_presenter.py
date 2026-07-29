"""Qt-free file-selection and active-batch coordination for import UI."""
from pathlib import Path
from app.application.imports import ImportStatus

class ImportPresenter:
    def __init__(self, picker, worker_factory, on_state=None, on_completed=None, on_error=None):
        self.picker,self.worker_factory=picker,worker_factory;self.on_state=on_state;self.on_completed=on_completed;self.on_error=on_error;self.worker=None;self._disposed=False
    @property
    def active(self): return self.worker is not None
    def choose_and_start(self):
        paths=tuple(Path(path) for path in self.picker())
        if self._disposed or not paths or self.active:return False
        self.worker=self.worker_factory(paths); self.worker.state_changed.connect(self._state); self.worker.completed.connect(self._completed); self.worker.failed.connect(self._failed); self.worker.finished.connect(self._finished); self.worker.start(); return True
    def cancel(self):
        if self.worker:self.worker.cancel()
    def dispose(self):
        if self._disposed:return
        self._disposed=True;self.cancel()
    def _state(self,state):
        if not self._disposed and self.on_state:self.on_state(state)
    def _completed(self,state):
        if not self._disposed and self.on_completed:self.on_completed(state)
    def _failed(self,message):
        if not self._disposed and self.on_error:self.on_error(message)
    def _finished(self, _unused=None): self.worker=None
def progress_text(state):
    current=next((item.path.name for item in state.items if item.status is ImportStatus.IMPORTING), "")
    return f"{current} — {state.completed_count}/{state.total_files}; imported {state.imported_count}, duplicates {state.duplicate_count}, failed {state.failed_count}"
