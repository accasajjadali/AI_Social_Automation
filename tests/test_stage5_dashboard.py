from dataclasses import dataclass

from app.application.dashboard import DashboardController, DashboardProjectSummary


@dataclass(frozen=True)
class Project: id: str
@dataclass(frozen=True)
class Job: project_id: str; status: str


class Assets:
    def list_for_workspace(self, workspace, limit=10): return ("new",) if workspace == "w" else ()
    def count_for_workspace(self, workspace): return 1 if workspace == "w" else 0


class Projects:
    def __init__(self): self.items = (Project("p2"), Project("p1"))
    def recent(self, limit, workspace): return self.items[:limit]
    def list(self, workspace): return self.items


class Queue:
    def __init__(self): self.jobs = (Job("p1", "queued"), Job("p1", "completed"), Job("other", "failed"))
    def list(self): return self.jobs


def test_dashboard_uses_real_injected_data_with_deterministic_counts_and_order():
    state = DashboardController(assets=Assets(), projects=Projects(), render_queue=Queue(), workspace_id="w").refresh()
    assert state.media_count == 1 and state.project_count == 2
    assert state.recent_projects == (DashboardProjectSummary("p2", "p2"), DashboardProjectSummary("p1", "p1"))
    assert state.render_counts == (("completed", 1), ("queued", 1))


def test_dashboard_truthfully_handles_empty_data_and_preserves_prior_value_on_failure():
    controller = DashboardController(workspace_id="w")
    assert controller.refresh() == controller._state
    controller = DashboardController(assets=Assets(), workspace_id="w"); good = controller.refresh()
    class BrokenAssets:
        def list_for_workspace(self, *_args, **_kwargs): raise RuntimeError("offline")
    controller.assets = BrokenAssets(); failed = controller.refresh()
    assert failed.media_count == good.media_count and failed.message == "Could not refresh dashboard: offline"


def test_dashboard_subscription_is_single_use_and_disposal_ignores_stale_callbacks():
    class Publisher:
        def __init__(self): self.callbacks = []
        def subscribe(self, callback):
            self.callbacks.append(callback)
            return lambda: self.callbacks.remove(callback)
        def publish(self):
            for callback in tuple(self.callbacks): callback()
    publisher = Publisher(); controller = DashboardController(assets=Assets(), workspace_id="w")
    assert controller.subscribe_refresh(publisher) and not controller.subscribe_refresh(publisher)
    publisher.publish(); state = controller.state
    controller.dispose(); publisher.publish()
    assert controller.state == state and publisher.callbacks == []


def test_dashboard_refreshes_once_for_each_injected_render_queue_event():
    class PublisherQueue(Queue):
        def __init__(self): super().__init__(); self.callbacks = []
        def subscribe(self, callback): self.callbacks.append(callback); return lambda: self.callbacks.remove(callback)
        def publish(self):
            for callback in tuple(self.callbacks): callback()
    queue = PublisherQueue(); controller = DashboardController(projects=Projects(), render_queue=queue, workspace_id="w")
    assert controller.subscribe_refresh(queue)
    queue.jobs = (Job("p1", "running"),); queue.publish()
    assert controller.state.render_counts == (("running", 1),)
