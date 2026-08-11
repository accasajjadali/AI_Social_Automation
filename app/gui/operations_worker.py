"""Qt adapter for bounded local operations; business decisions stay Qt-free."""
from PySide6.QtCore import QObject, QThread, Signal, Slot


class OperationsWorker(QObject):
    completed = Signal(object)
    finished = Signal()

    def __init__(self, operation):
        super().__init__(); self.operation = operation; self.cancelled = False

    @Slot()
    def run(self):
        try:
            if not self.cancelled: self.completed.emit(self.operation())
        finally:
            self.finished.emit()

    @Slot()
    def cancel(self): self.cancelled = True


class OperationsWorkerHandle(QObject):
    """Owns one worker/thread and supports cooperative non-destructive cancel."""
    def __init__(self, operation):
        super().__init__(); self.thread=QThread(); self.worker=OperationsWorker(operation); self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run); self.worker.finished.connect(self.thread.quit); self.worker.finished.connect(self.worker.deleteLater); self.thread.finished.connect(self.thread.deleteLater)
        self.completed=self.worker.completed; self.finished=self.thread.finished
    def start(self): self.thread.start()
    def cancel(self): self.worker.cancel()
