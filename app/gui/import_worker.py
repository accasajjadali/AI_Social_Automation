"""Qt adapter that runs the framework-neutral import controller off the UI thread."""
from pathlib import Path
from PySide6.QtCore import QObject, QThread, Signal, Slot

class ImportWorker(QObject):
    started = Signal()
    state_changed = Signal(object)
    completed = Signal(object)
    failed = Signal(str)
    finished = Signal()
    def __init__(self, controller, sources):
        super().__init__(); self.controller=controller; self.sources=tuple(Path(source) for source in sources)
    @Slot()
    def run(self):
        self.started.emit()
        previous=self.controller.notify
        self.controller.notify=lambda state:(previous(state) if previous else None, self.state_changed.emit(state))
        try:
            result=self.controller.run(self.sources); self.completed.emit(result)
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            self.finished.emit()
    @Slot()
    def cancel(self): self.controller.cancel()

class ImportWorkerHandle(QObject):
    """Owns worker/thread lifetime and exposes cooperative cancellation."""
    def __init__(self, controller, sources):
        super().__init__(); self.thread=QThread(); self.worker=ImportWorker(controller,sources); self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run); self.worker.finished.connect(self.thread.quit); self.worker.finished.connect(self.worker.deleteLater); self.thread.finished.connect(self.thread.deleteLater)
        self.state_changed=self.worker.state_changed; self.completed=self.worker.completed; self.failed=self.worker.failed; self.finished=self.thread.finished
    def start(self): self.thread.start()
    def cancel(self): self.worker.cancel()
