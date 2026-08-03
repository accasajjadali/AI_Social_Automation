from pathlib import Path

from app.application.publishing_integration import PublishingIntegrationController
from app.application.publishing_policy import (
    PublishingAccountReadiness,
    PublishingPreflightRequest,
    PublishingPreflightService,
)
from app.domain.publishing import (
    Caption,
    Hashtags,
    PostDraft,
    PublishingAccountReference,
    PublishingPlatform,
    SelectedMediaReference,
    SelectedPlatforms,
)


class Repository:
    def __init__(self):
        self.entries = {}
    def find_identity(self, workspace_id, publication_id):
        return self.entries.get((workspace_id, publication_id))
    def list(self, workspace_id):
        return tuple(item for item in self.entries.values() if item.workspace_id == workspace_id)
    def get(self, workspace_id, entry_id):
        return next((item for item in self.entries.values() if item.workspace_id == workspace_id and item.id == entry_id), None)


class Queue:
    def __init__(self):
        self.repository = Repository()
        self.enqueued = []
    def enqueue(self, workspace_id, publication_id, entry_id, available_at=None):
        entry = type("Entry", (), {
            "id": entry_id, "workspace_id": workspace_id,
            "scheduled_publication_id": publication_id, "status": "queued",
            "attempt_generation": 0, "available_at": available_at,
            "safe_error_code": None, "safe_error_message": None,
        })()
        self.repository.entries[(workspace_id, publication_id)] = entry
        self.enqueued.append(entry)
        return entry


class OfflineOrchestrator:
    def can_dispatch(self, entry): return False
    def shutdown(self): pass


def request(path, *, platform=PublishingPlatform.YOUTUBE, title="Title", connected=True, active=True, workspace="workspace", publication_id="publication", caption="caption"):
    account = PublishingAccountReference("account", platform)
    draft = PostDraft(SelectedMediaReference("media", path), Caption(caption), Hashtags(), SelectedPlatforms((platform,)))
    return PublishingPreflightRequest(workspace, publication_id, draft, (PublishingAccountReadiness(account, connected, active),), title)


def policy(queue, exists=lambda value: value == "workspace"):
    return PublishingPreflightService(workspace_id="workspace", supported_extensions=(".mp4",), queue=queue, workspace_exists=exists)


def test_preflight_accepts_local_supported_media_and_ready_account(tmp_path):
    media = tmp_path / "video.mp4"; media.write_bytes(b"video")
    result = policy(Queue()).validate(request(media))
    assert result.is_ready and result.issues == ()


def test_preflight_reports_workspace_media_metadata_and_account_in_deterministic_order(tmp_path):
    result = policy(Queue(), exists=lambda _value: False).validate(
        request(tmp_path / "missing.mov", workspace="other", title="", connected=False)
    )
    assert [issue.code for issue in result.issues] == [
        "workspace_unavailable", "media_unavailable", "youtube_title", "youtube_account"
    ]


def test_preflight_rejects_platform_specific_metadata_and_account_readiness(tmp_path):
    media = tmp_path / "video.mp4"; media.write_bytes(b"video")
    instagram = policy(Queue()).validate(request(media, platform=PublishingPlatform.INSTAGRAM, caption="", connected=False))
    assert [issue.code for issue in instagram.issues] == ["instagram_caption", "instagram_account"]
    facebook = policy(Queue()).validate(request(media, platform=PublishingPlatform.FACEBOOK, title="", caption=""))
    assert [issue.code for issue in facebook.issues] == ["facebook_metadata"]


def test_preflight_prevents_duplicate_publication_identity(tmp_path):
    media = tmp_path / "video.mp4"; media.write_bytes(b"video")
    queue = Queue(); queue.enqueue("workspace", "publication", "old")
    result = policy(queue).validate(request(media))
    assert [issue.code for issue in result.issues] == ["duplicate_publication"]


def test_controller_queues_only_ready_preflight_and_exposes_safe_issue_state(tmp_path):
    media = tmp_path / "video.mp4"; media.write_bytes(b"video")
    queue = Queue()
    controller = PublishingIntegrationController(
        workspace_id="workspace", queue=queue, orchestrator=OfflineOrchestrator(), preflight=policy(queue)
    )
    blocked = controller.preflight_and_enqueue(request(tmp_path / "missing.mp4"), "entry")
    assert not queue.enqueued and blocked.preflight.issues and "Publication needs attention" in blocked.message
    ready = controller.preflight_and_enqueue(request(media), "entry")
    assert len(queue.enqueued) == 1
    assert ready.preflight.is_ready
    assert ready.queue_items[0].entry_id == "entry"
