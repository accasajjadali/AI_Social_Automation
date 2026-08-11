"""Qt-free friendly error and idempotent application shutdown coordination."""
from dataclasses import dataclass


@dataclass(frozen=True)
class FriendlyErrorState:
    message: str = ""
    count: int = 0


class FriendlyErrorReporter:
    """Keeps one user-facing error for a logical failure without tracebacks."""
    def __init__(self): self.state = FriendlyErrorState()
    def report(self, context, error):
        message = f"{context}: {error}" if str(error) else context
        if self.state.message == message: return self.state
        self.state = FriendlyErrorState(message, self.state.count + 1)
        return self.state
    def clear(self): self.state = FriendlyErrorState(); return self.state


@dataclass(frozen=True)
class ShutdownState:
    is_shutting_down: bool = False
    is_complete: bool = False
    message: str = ""


class ApplicationShutdownController:
    """Cancels injected local workers once; never removes user media or outputs."""
    def __init__(self, *, render_workers=None, cancellables=(), disposables=(), errors=None):
        self.render_workers = render_workers
        self.cancellables = tuple(cancellables)
        self.disposables = tuple(disposables)
        self.errors = errors or FriendlyErrorReporter()
        self.state = ShutdownState()

    def shutdown(self):
        if self.state.is_complete: return self.state
        self.state = ShutdownState(True, False)
        try:
            if self.render_workers is not None: self.render_workers.shutdown()
            for cancellable in self.cancellables:
                if hasattr(cancellable, "cancel"): cancellable.cancel()
            for disposable in self.disposables:
                if hasattr(disposable, "dispose"): disposable.dispose()
                elif hasattr(disposable, "close"): disposable.close()
        except Exception as error:
            message = self.errors.report("Could not finish shutdown", error).message
            self.state = ShutdownState(True, False, message)
            return self.state
        self.state = ShutdownState(True, True)
        return self.state
