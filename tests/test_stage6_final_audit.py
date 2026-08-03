"""Deterministic final Stage 6 integration and source-safety audit."""

from datetime import UTC, datetime
from pathlib import Path

from app.application.composition import compose_application
from app.application.publishing_queue import PublishingQueueService
from app.application.publishing_orchestrator import PublishingOrchestrator
from app.database.session import create_database, create_session_factory
from app.domain.publishing import (
    Caption,
    Hashtags,
    PostDraft,
    PublishingAccountReference,
    PublishingPlatform,
    SelectedMediaReference,
    SelectedPlatforms,
)
from app.platforms.publishing_adapters import FakePublishingPlatformAdapter
from app.repositories.publishing_queue import PublishingQueueRepository
from app.security.publishing_credentials import CredentialMaterial, CredentialReference, FakeCredentialProvider


def test_composed_fake_publication_lifecycle_is_secret_safe_and_shutdown_safe(tmp_path):
    url = f"sqlite:///{tmp_path / 'audit.db'}"
    create_database(url)
    queue = PublishingQueueService(PublishingQueueRepository(create_session_factory(url)))
    account = PublishingAccountReference("account", PublishingPlatform.YOUTUBE)
    reference = CredentialReference("credential", account)
    credentials = FakeCredentialProvider()
    credentials.store(reference, CredentialMaterial("audit-secret"))
    draft = PostDraft(
        SelectedMediaReference("media", "video.mp4"), Caption("caption"), Hashtags(),
        SelectedPlatforms((PublishingPlatform.YOUTUBE,)),
    )
    adapter = FakePublishingPlatformAdapter(PublishingPlatform.YOUTUBE)
    orchestrator = PublishingOrchestrator(
        queue,
        resolve_work=lambda _schedule: (account, reference, draft),
        credentials=credentials,
        adapters={PublishingPlatform.YOUTUBE: adapter},
        now=lambda: datetime(2026, 1, 1, tzinfo=UTC),
        attempt_id=lambda entry: f"attempt-{entry.attempt_generation}",
    )
    container = compose_application(
        workspace_id="workspace", publishing_queue=queue, publishing_orchestrator=orchestrator
    )
    controller = container.publishing
    controller.enqueue("schedule", "entry")
    state = controller.publish("entry")
    assert state.queue_items[0].status == "published"
    assert adapter.submitted_attempt_ids == ("attempt-1",)
    assert "audit-secret" not in repr(state)
    container.shutdown.shutdown()
    assert controller.state.is_disposed and orchestrator.is_shutdown


def test_stage6_sources_have_no_pending_or_live_execution_mechanisms():
    root = Path(__file__).parents[1]
    sources = (
        root / "app/application/account_connections.py",
        root / "app/application/post_composer.py",
        root / "app/application/publishing_integration.py",
        root / "app/application/publishing_orchestrator.py",
        root / "app/application/publishing_queue.py",
        root / "app/domain/publishing.py",
        root / "app/domain/publishing_schedules.py",
        root / "app/gui/publishing_queue.py",
        root / "app/platforms/publishing_adapters.py",
        root / "app/repositories/publishing_queue.py",
        root / "app/security/publishing_credentials.py",
    )
    forbidden = ("TODO", "FIXME", "shell=True", "pickle", "webbrowser", "requests.", "httpx.", "urllib.request")
    text = "\n".join(path.read_text(encoding="utf-8") for path in sources)
    assert not any(token in text for token in forbidden)
