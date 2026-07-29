"""Qt-free, repository-backed dashboard presentation state."""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class DashboardProjectSummary:
    id: str
    name: str


@dataclass(frozen=True)
class DashboardMediaSummary:
    id: str
    filename: str


@dataclass(frozen=True)
class DashboardPresentationState:
    media_count: int = 0
    project_count: int = 0
    render_counts: tuple[tuple[str, int], ...] = ()
    recent_projects: tuple = ()
    recent_media: tuple = ()
    message: str = ""
    is_empty: bool = True


class DashboardController:
    """One injected read boundary for truthful dashboard metrics."""
    def __init__(self, *, assets=None, projects=None, render_queue=None, workspace_id=""):
        self.assets, self.projects, self.render_queue, self.workspace_id = assets, projects, render_queue, workspace_id
        self._state = DashboardPresentationState()
        self._disposed = False
        self._unsubscribe = ()

    @property
    def state(self): return self._state

    def subscribe_refresh(self, publisher):
        """Bind an injected publisher once; widgets never own the subscription."""
        if self._disposed or self._unsubscribe: return False
        detach = publisher.subscribe(self.refresh)
        self._unsubscribe = (detach,) if callable(detach) else ()
        return True

    def dispose(self):
        if self._disposed: return
        self._disposed = True
        for detach in self._unsubscribe:
            detach()
        self._unsubscribe = ()

    def refresh(self):
        if self._disposed: return self._state
        try:
            media = () if self.assets is None or not self.workspace_id else tuple(self.assets.list_for_workspace(self.workspace_id, limit=10))
            media_count = 0 if self.assets is None or not self.workspace_id else self.assets.count_for_workspace(self.workspace_id)
            all_projects = () if self.projects is None else tuple(self.projects.list(self.workspace_id))
            projects = () if self.projects is None else tuple(self.projects.recent(10, self.workspace_id))
            project_count = len(all_projects)
            project_ids = {getattr(project, "id", None) for project in all_projects}
            jobs = () if self.render_queue is None else tuple(job for job in self.render_queue.list() if not project_ids or job.project_id in project_ids)
            counts = tuple(sorted(Counter(job.status for job in jobs).items()))
            project_summaries = tuple(DashboardProjectSummary(str(project.id), str(getattr(project, "name", project.id))) for project in projects)
            media_summaries = tuple(DashboardMediaSummary(str(getattr(asset, "id", asset)), str(getattr(asset, "filename", asset))) for asset in media)
            self._state = DashboardPresentationState(media_count, project_count, counts, project_summaries, media_summaries, "", not (media_count or project_count or counts))
        except Exception as error:
            self._state = DashboardPresentationState(
                self._state.media_count, self._state.project_count, self._state.render_counts,
                self._state.recent_projects, self._state.recent_media, f"Could not refresh dashboard: {error}", self._state.is_empty,
            )
        return self._state
