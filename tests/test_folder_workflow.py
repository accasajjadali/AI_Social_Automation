from uuid import uuid4
from types import SimpleNamespace

from app.application.folder_routing import FolderAccountMapping, MappingSourceFile, SourceFolder
from app.application.folder_workflow import FolderWorkflowController, FolderWorkflowError
from app.application.folder_youtube_pilot import FolderYouTubePilotError
from app.application.video_vision_analysis import VideoVisionAnalysisError
from app.database.models import SocialAccount, User, Workspace
from app.database.session import create_database, create_session_factory
from app.domain.publishing import PublishingPlatform
from app.repositories.folder_routing import FolderRoutingRepository
from app.repositories.folder_video_reviews import FolderVideoReviewRepository


_DRAFT = {
    "summary": "A local video summary.", "hook": "Watch this local video.",
    "title": "Local Video", "description": "A reviewed local video.",
    "tags": ["local", "video", "nature", "art", "review"],
    "hashtags": ["#Local", "#Video", "#Review"],
    "edit_guidance": "Review the opening frame before any later edit.",
}


class _Vision:
    def __init__(self): self.calls = []
    def analyze(self, source_path, *, channel_context):
        from app.application.video_vision_analysis import VideoVisionDraft
        self.calls.append((source_path, channel_context))
        return VideoVisionDraft.from_mapping(_DRAFT)


class _Scanner:
    def __init__(self): self.calls = []
    def scan_mapping(self, workspace_id, mapping_id): self.calls.append((workspace_id, mapping_id)); return object()


def _controller(tmp_path, *, vision=None):
    url = f"sqlite:///{(tmp_path / 'workflow.sqlite3').as_posix()}"; create_database(url); sessions = create_session_factory(url)
    with sessions.begin() as session:
        session.add(User(id="user", username="user", email="user@example.test", password_hash="x")); session.add(Workspace(id="workspace", name="W", slug="w", owner_user_id="user")); session.add_all((SocialAccount(id="a", workspace_id="workspace", platform="youtube", account_name="A", display_name="A", account_identifier="channel-a"), SocialAccount(id="b", workspace_id="workspace", platform="youtube", account_name="B", display_name="B", account_identifier="channel-b")))
    repo = FolderRoutingRepository(sessions); scanner = _Scanner()
    for identifier, account, identity in (("map-a", "a", "channel-a"), ("map-b", "b", "channel-b")):
        repo.create_folder(SourceFolder(f"folder-{identifier}", "workspace", str(tmp_path / identifier), identifier))
        repo.create_mapping(FolderAccountMapping(identifier, "workspace", f"folder-{identifier}", account, PublishingPlatform.YOUTUBE, identity))
    repo.get_or_create_source_file(MappingSourceFile("source-a", "workspace", "map-a", "fingerprint", str(tmp_path / "a.mp4")))
    repo.get_or_create_source_file(MappingSourceFile("source-b", "workspace", "map-b", "fingerprint", str(tmp_path / "b.mp4")))
    return FolderWorkflowController(repo, scanner, "workspace", vision_analysis=vision,
        reviews=FolderVideoReviewRepository(sessions)), repo, scanner


def _approve(controller, mapping_id="map-a", source_id="source-a"):
    controller.analyze(mapping_id, source_id)
    controller.approve(mapping_id, source_id, _DRAFT)


def test_workflow_is_mapping_isolated_and_repeated_start_is_idempotent(tmp_path):
    controller, repo, scanner = _controller(tmp_path)
    assert [item.source_file_id for item in controller.refresh("map-a")] == ["source-a"]
    controller.scan("map-a"); assert scanner.calls == [("workspace", "map-a")]
    controller._vision_analysis = _Vision(); _approve(controller)
    first = controller.start("map-a", "source-a"); second = controller.start("map-a", "source-a")
    assert first.id == second.id
    assert repo.list_source_files("workspace", "map-b")[0].state.value == "discovered"


def test_pause_blocks_new_work_and_resume_preserves_mapping_identity(tmp_path):
    controller, _repo, _scanner = _controller(tmp_path)
    controller.pause("map-a")
    try: controller.start("map-a", "source-a")
    except ValueError as error: assert "paused" in str(error)
    else: raise AssertionError("paused mapping accepted work")
    assert controller.resume("map-a").id == "map-a"


def test_analysis_is_selected_source_only_and_does_not_change_source_or_workflow(tmp_path):
    vision = _Vision(); controller, repo, _scanner = _controller(tmp_path, vision=vision)
    source_path = tmp_path / "a.mp4"; source_path.write_bytes(b"unchanged source")

    review = controller.analyze("map-a", "source-a")

    assert vision.calls == [(str(source_path), "youtube channel channel-a. Content series: map-a.")]
    assert review.draft.title == "Local Video" and review.approved is False
    assert source_path.read_bytes() == b"unchanged source"
    assert repo.list_source_files("workspace", "map-a")[0].state.value == "discovered"
    assert repo.list_runs("workspace", "map-a") == ()


def test_analysis_preserves_only_safe_video_analysis_error(tmp_path):
    class FailedVision:
        def analyze(self, *_args, **_kwargs):
            raise VideoVisionAnalysisError(
                "Local Ollama rejected the generation request: model runner failed."
            )

    controller, _repo, _scanner = _controller(tmp_path, vision=FailedVision())

    with __import__("pytest").raises(FolderWorkflowError, match="model runner failed"):
        controller.analyze("map-a", "source-a")


def test_workflow_transition_requires_approval_and_edits_revoke_it(tmp_path):
    controller, repo, _scanner = _controller(tmp_path, vision=_Vision())
    controller.analyze("map-a", "source-a")
    try: controller.start("map-a", "source-a")
    except ValueError as error: assert "Approve" in str(error)
    else: raise AssertionError("unapproved review started workflow")
    assert repo.list_source_files("workspace", "map-a")[0].state.value == "discovered"

    approved = controller.approve("map-a", "source-a", {**_DRAFT, "title": "Edited title"})
    assert approved.approved and approved.draft.title == "Edited title"
    changed = controller.update_review("map-a", "source-a", {**_DRAFT, "title": "Changed again"})
    assert changed.approved is False
    try: controller.start("map-a", "source-a")
    except ValueError: pass
    else: raise AssertionError("edited review retained stale approval")


def test_youtube_pilot_preserves_safe_preparation_error(tmp_path):
    class FailedPilot:
        def prepare(self, *_args):
            raise FolderYouTubePilotError(
                "The connected YouTube channel does not match this mapping."
            )

    controller, _repo, _scanner = _controller(tmp_path)
    controller._youtube_pilot = FailedPilot()

    with __import__("pytest").raises(FolderWorkflowError, match="does not match"):
        controller.prepare_youtube_pilot("map-a", "source-a")


def test_active_mapping_run_queues_another_approved_source(tmp_path):
    controller, repo, _scanner = _controller(tmp_path, vision=_Vision())
    _approve(controller)
    active = controller.start("map-a", "source-a")
    repo.get_or_create_source_file(
        MappingSourceFile(
            "source-a-2", "workspace", "map-a", "fingerprint-2",
            str(tmp_path / "a-2.mp4"),
        )
    )
    _approve(controller, "map-a", "source-a-2")

    reused = controller.start("map-a", "source-a-2")

    assert reused.id == active.id
    source = next(
        item for item in repo.list_source_files("workspace", "map-a")
        if item.id == "source-a-2"
    )
    assert source.state.value == "queued"


def test_batch_analysis_creates_all_missing_reviews_for_one_mapping(tmp_path):
    vision = _Vision()
    controller, _repo, _scanner = _controller(tmp_path, vision=vision)

    result = controller.analyze_all("map-a")

    assert result.analyzed == 1 and result.failed == 0
    assert controller.review("map-a", "source-a") is not None
    assert controller.review("map-b", "source-b") is None


def test_one_batch_confirmation_approves_renders_and_schedules_reviewed_sources(tmp_path):
    controller, _repo, _scanner = _controller(tmp_path, vision=_Vision())
    controller.analyze("map-a", "source-a")

    class Renderer:
        def __init__(self): self.completed = set()
        def current_completed(self, workspace_id, mapping_id, source_id):
            return object() if source_id in self.completed else None
        def render(self, workspace_id, mapping_id, source_id, *, progress=None):
            self.completed.add(source_id)
            return object()
        def status(self, workspace_id, mapping_id, source_id): return None

    class RenderScheduler:
        def __init__(self): self.scheduled = set()
        def status(self, mapping_id, source_id):
            return object() if source_id in self.scheduled else None
        def schedule(self, mapping_id, source_id):
            self.scheduled.add(source_id)
            return object()

    controller._approved_renderer = Renderer()
    controller._render_scheduler = RenderScheduler()

    result = controller.approve_and_prepare_all_reviewed(
        "map-a", confirmed=True
    )

    assert (result.approved, result.rendered, result.scheduled, result.failed) == (
        1, 1, 1, 0,
    )
    assert controller.review("map-a", "source-a").approved


def test_public_autopilot_prepares_one_unscheduled_video_without_per_video_clicks(tmp_path):
    controller, _repo, _scanner = _controller(tmp_path, vision=_Vision())

    class Renderer:
        def __init__(self): self.completed = set()
        def current_completed(self, _workspace, _mapping, source_id):
            return object() if source_id in self.completed else None
        def render(self, _workspace, _mapping, source_id, *, progress=None):
            self.completed.add(source_id)
            return object()

    class Scheduler:
        def __init__(self): self.scheduled = set()
        def status(self, _mapping, source_id):
            return object() if source_id in self.scheduled else None
        def schedule(self, _mapping, source_id):
            self.scheduled.add(source_id)
            return object()

    controller._approved_renderer = Renderer()
    controller._render_scheduler = Scheduler()
    controller._scheduled_private_uploads = SimpleNamespace(
        status=lambda _mapping: SimpleNamespace(enabled=True, public_enabled=True),
        tick=lambda: (),
    )

    events = controller.tick_folder_autopilot("map-a")

    assert events[-1].state == "prepared"
    assert controller.review("map-a", "source-a").approved
    assert "source-a" in controller._approved_renderer.completed
    assert "source-a" in controller._render_scheduler.scheduled


def test_confirmed_youtube_source_is_retained_in_main_folder(tmp_path):
    controller, repo, _scanner = _controller(tmp_path, vision=_Vision())
    source_root = tmp_path / "map-a"
    source_root.mkdir(exist_ok=True)
    original = source_root / "a.mp4"
    original.write_bytes(b"original video")
    repo.relocate_source_file("workspace", "source-a", str(original))
    for state in ("queued", "processing", "rendered", "scheduled"):
        repo.transition_source_file("workspace", "source-a", state)
    repo.transition_source_file(
        "workspace", "source-a", "published", remote_post_id="youtube-id"
    )

    events = controller._archive_confirmed_sources("map-a")

    assert original.read_bytes() == b"original video"
    assert not (source_root / "Scheduled Already").exists()
    assert repo.list_source_files("workspace", "map-a")[0].source_path == str(original)
    assert events[-1].state == "retained"


def test_background_tick_drives_every_enabled_public_mapping(tmp_path):
    controller, _repo, _scanner = _controller(tmp_path)
    calls = []
    controller.scheduled_private_upload_status = lambda _mapping_id: SimpleNamespace(
        enabled=True, public_enabled=True
    )
    controller.tick_folder_autopilot = lambda mapping_id: (
        calls.append(mapping_id) or SimpleNamespace(mapping_id=mapping_id),
    )

    events = controller.tick_all_folder_autopilots()

    assert calls == ["map-a", "map-b"]
    assert len(events) == 2



def test_autopilot_rerenders_cancelled_scheduled_source_without_new_slot(tmp_path):
    controller, repo, _scanner = _controller(tmp_path, vision=_Vision())

    for state in ("queued", "processing", "rendered", "scheduled"):
        repo.transition_source_file("workspace", "source-a", state)

    mapping = repo.get_mapping("workspace", "map-a")
    configuration = dict(mapping.configuration)
    configuration["tiktok_cloud"] = {
        "enabled": True,
        "jobs": {
            "source-a": {
                "job_id": "cancelled-square",
                "status": "cancelled",
                "scheduled_at": "2026-01-02T01:00:00+00:00",
            }
        },
    }
    repo.update_mapping_configuration("workspace", "map-a", configuration)

    class Renderer:
        def __init__(self):
            self.completed = set()

        def current_completed(self, _workspace, _mapping, source_id):
            return object() if source_id in self.completed else None

        def render(self, _workspace, _mapping, source_id, *, progress=None):
            self.completed.add(source_id)
            return object()

    class Scheduler:
        def status(self, _mapping, _source_id):
            return None

        def schedule(self, _mapping, _source_id):
            raise AssertionError("A replacement render must retain the original slot.")

    controller._approved_renderer = Renderer()
    controller._render_scheduler = Scheduler()
    controller._scheduled_private_uploads = SimpleNamespace(
        status=lambda _mapping: SimpleNamespace(
            enabled=True, public_enabled=True
        ),
        tick=lambda: (),
    )

    events = controller.tick_folder_autopilot("map-a")

    assert "source-a" in controller._approved_renderer.completed
    assert any(
        event.state == "prepared" and "preserving" in event.message
        for event in events
    )
