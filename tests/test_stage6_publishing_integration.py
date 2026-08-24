import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import UTC, datetime

from PySide6.QtWidgets import QApplication

from app.application.composition import compose_application
from app.application.publishing_integration import PublishingIntegrationController
from app.application.publishing_orchestrator import PublishingOrchestrator
from app.application.publishing_queue import PublishingQueueService
from app.database.session import create_database, create_session_factory
from app.gui.main_window import MainWindow
from app.repositories.publishing_queue import PublishingQueueRepository


def make_controller(tmp_path):
    url = f"sqlite:///{tmp_path / 'publishing.db'}"
    create_database(url)
    queue = PublishingQueueService(PublishingQueueRepository(create_session_factory(url)))
    orchestrator = PublishingOrchestrator(
        queue,
        resolve_work=None,
        credentials=None,
        adapters={},
        now=lambda: datetime(2026, 1, 1, tzinfo=UTC),
        attempt_id=lambda entry: f"attempt-{entry.attempt_generation}",
    )
    return queue, orchestrator, PublishingIntegrationController(
        workspace_id="workspace", queue=queue, orchestrator=orchestrator
    )


def test_composed_controller_enqueues_refreshes_and_exposes_safe_action_state(tmp_path):
    _queue, _orchestrator, controller = make_controller(tmp_path)
    state = controller.enqueue("schedule", "entry")
    item = state.queue_items[0]
    assert item.entry_id == "entry"
    assert item.status == "queued"
    assert item.can_publish and item.can_cancel and not item.can_retry
    assert "credential" not in repr(state).lower()


def test_refresh_exposes_only_safe_external_publication_result(tmp_path):
    queue, _orchestrator, controller = make_controller(tmp_path)
    entry = queue.enqueue("workspace", "schedule", "entry")
    entry = queue.transition(entry, "processing")
    queue.transition(entry, "published", generation=1, external_publication_id="video_123")
    item = controller.refresh().queue_items[0]
    assert item.status == "published"
    assert item.external_publication_id == "video_123"
    assert not item.safe_error


def test_cancel_prevents_dispatch_and_refreshes_action_state(tmp_path):
    queue, orchestrator, controller = make_controller(tmp_path)
    controller.enqueue("schedule", "entry")
    controller.cancel("entry")
    assert queue.repository.get("workspace", "entry").status == "cancelled"
    assert orchestrator.dispatch(queue.repository.get("workspace", "entry")) is None
    item = controller.refresh().queue_items[0]
    assert not item.can_publish and not item.can_cancel


def test_retry_and_unavailable_errors_stay_at_controller_boundary(tmp_path):
    queue, _orchestrator, controller = make_controller(tmp_path)
    entry = queue.enqueue("workspace", "schedule", "entry")
    entry = queue.transition(entry, "processing")
    entry = queue.transition(entry, "failed", generation=1, error_code="submission_failed", error_message="safe")
    state = controller.retry(entry.id)
    assert state.queue_items[0].status == "queued"
    state = controller.publish("missing")
    assert "Could not publish" in state.message
    assert "traceback" not in state.message.casefold()


def test_controller_error_message_does_not_expose_internal_exception_text(tmp_path):
    class BrokenQueue:
        repository = type("Repository", (), {"list": lambda self, workspace: (_ for _ in ()).throw(RuntimeError("secret internal failure"))})()

    controller = PublishingIntegrationController(
        workspace_id="workspace",
        queue=BrokenQueue(),
        orchestrator=type("Orchestrator", (), {"shutdown": lambda self: None})(),
    )
    state = controller.refresh()
    assert "Could not refresh publishing queue" in state.message
    assert "secret internal failure" not in state.message


def test_composition_injects_one_publishing_controller_and_page_disposes_it(tmp_path):
    application = QApplication.instance() or QApplication([])
    queue, orchestrator, controller = make_controller(tmp_path)
    container = compose_application(
        workspace_id="workspace",
        publishing_queue=queue,
        publishing_orchestrator=orchestrator,
    )
    assert container.publishing is not None
    window = MainWindow(container=container, rename_provider=lambda _: None, confirm_delete=lambda: False)
    assert window.publishing_page.controller is container.publishing
    assert window.publishing_page.refresh_button.isEnabled()
    window.close()
    application.processEvents()
    assert container.publishing.state.is_disposed and orchestrator.is_shutdown


def test_composed_refresh_reads_injected_accounts_and_composer_without_widget_dependencies(tmp_path):
    class Accounts:
        def __init__(self):
            self.calls = 0
        def refresh(self):
            self.calls += 1
            return type("State", (), {"accounts": ("account-state",)})()
        def dispose(self):
            pass

    class Composer:
        state = type("State", (), {"draft": "draft-state"})()
        def dispose(self):
            pass

    queue, orchestrator, _controller = make_controller(tmp_path)
    accounts, composer = Accounts(), Composer()
    container = compose_application(
        workspace_id="workspace",
        publishing_queue=queue,
        publishing_orchestrator=orchestrator,
        account_connections=accounts,
        post_composer=composer,
    )
    state = container.publishing.refresh()
    assert state.accounts == ("account-state",)
    assert state.draft == "draft-state"
    assert accounts.calls == 1
