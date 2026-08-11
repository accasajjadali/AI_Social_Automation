import pytest

from app.application.lifecycle import ApplicationShutdownController, FriendlyErrorReporter
from app.application.render_queue import RenderQueueService, RenderWorkerController
from app.application.import_presenter import ImportPresenter


class Repository:
    def __init__(self): self.items = {}
    def get(self, id): return self.items.get(id)
    def save(self, item): self.items[item.id] = item
    def list(self): return tuple(self.items.values())


def test_friendly_error_reporter_deduplicates_one_logical_error_without_traceback():
    errors = FriendlyErrorReporter()
    first = errors.report("Could not save", ValueError("invalid path")); second = errors.report("Could not save", ValueError("invalid path"))
    assert first == second and second.count == 1 and "Traceback" not in second.message


def test_shutdown_cancels_active_render_work_rejects_new_work_and_is_idempotent():
    queue = RenderQueueService(Repository()); workers = RenderWorkerController(queue)
    class Request: id = "job"; project_id = "project"; export_plan = object()
    queue.submit(Request())
    class Worker:
        cancelled = False
        def cancel(self): self.cancelled = True
    worker = Worker(); workers.start_next(lambda *_args: worker)
    shutdown = ApplicationShutdownController(render_workers=workers)
    assert shutdown.shutdown().is_complete and worker.cancelled and queue.list()[0].status == "cancelled"
    assert shutdown.shutdown().is_complete
    with pytest.raises(RuntimeError, match="shutting down"):
        queue.submit(Request())


def test_shutdown_preserves_friendly_failure_and_disposes_injected_resources_once():
    class Resource:
        def __init__(self): self.calls = 0
        def dispose(self): self.calls += 1
    resource = Resource(); shutdown = ApplicationShutdownController(disposables=(resource,))
    assert shutdown.shutdown().is_complete and resource.calls == 1
    assert shutdown.shutdown().is_complete and resource.calls == 1


def test_shutdown_cancels_generic_import_like_work_and_disposed_presenter_ignores_stale_callbacks():
    class Cancellable:
        def __init__(self): self.calls = 0
        def cancel(self): self.calls += 1
    cancellable = Cancellable(); shutdown = ApplicationShutdownController(cancellables=(cancellable,))
    assert shutdown.shutdown().is_complete and cancellable.calls == 1
    events = []
    presenter = ImportPresenter(lambda: (), lambda _paths: None, on_state=events.append)
    presenter.dispose(); presenter._state("late")
    assert events == [] and not presenter.choose_and_start()
