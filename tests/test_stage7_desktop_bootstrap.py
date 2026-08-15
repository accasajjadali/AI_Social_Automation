import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from app.application.desktop_bootstrap import DesktopStartupError, build_desktop_runtime
from app.config import load_settings
from app.services.container import ServiceContainer


def local_settings(tmp_path):
    return load_settings(root=Path(tmp_path))


def create_workspace(settings, slug="workspace"):
    services = ServiceContainer.build(settings)
    user = services.users.create("owner", "owner@example.test", "local-only")
    return services.workspaces.create("Workspace", slug, user.id)


def test_bootstrap_creates_a_safe_local_workspace_on_first_launch_then_reuses_it(tmp_path):
    settings = local_settings(tmp_path)
    runtime = build_desktop_runtime(settings_loader=lambda *_: settings)
    assert runtime.workspace_id
    assert runtime.application.desktop.assets is not None
    assert runtime.application.publishing is not None
    assert runtime.application.publishing.orchestrator.allow_dispatch is False
    assert runtime.application.ai_engine is not None
    assert runtime.application.ai_providers is not None
    assert runtime.application.ai_engine.provider_for("future-metadata").provider_id == "ollama"
    assert build_desktop_runtime(settings_loader=lambda *_: settings).workspace_id == runtime.workspace_id


def test_bootstrap_rejects_unknown_or_ambiguous_workspace_without_remote_work(tmp_path):
    settings = local_settings(tmp_path)
    first = create_workspace(settings, "first")
    services = ServiceContainer.build(settings)
    second_user = services.users.create("other", "other@example.test", "local-only")
    services.workspaces.create("Second", "second", second_user.id)
    with pytest.raises(DesktopStartupError, match="Select a workspace"):
        build_desktop_runtime(settings_loader=lambda *_: settings)
    with pytest.raises(DesktopStartupError, match="selected workspace"):
        build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id="missing")
    runtime = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=first.id)
    assert runtime.workspace_id == first.id


def test_startup_error_is_sanitized_and_does_not_echo_internal_exception():
    def broken_loader(*_args):
        raise OSError("credential material must stay private")

    with pytest.raises(DesktopStartupError, match="could not initialize local data") as error:
        build_desktop_runtime(settings_loader=broken_loader)
    assert "credential material" not in str(error.value)


def test_composed_shutdown_is_idempotent_and_preserves_local_queue_state(tmp_path):
    settings = local_settings(tmp_path)
    workspace = create_workspace(settings)
    runtime = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=workspace.id)
    runtime.application.publishing.enqueue("schedule", "entry")
    first = runtime.application.shutdown.shutdown()
    second = runtime.application.shutdown.shutdown()
    saved = runtime.application.publishing.queue.repository.get(workspace.id, "entry")
    assert first.is_complete and second.is_complete
    assert saved.status == "queued"
    assert runtime.application.publishing.state.is_disposed


def test_main_window_uses_the_single_composed_local_runtime(tmp_path):
    from app.gui.main_window import MainWindow

    settings = local_settings(tmp_path)
    workspace = create_workspace(settings)
    runtime = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=workspace.id)
    application = QApplication.instance() or QApplication([])
    window = MainWindow(container=runtime.application, rename_provider=lambda _: None, confirm_delete=lambda: False)
    assert window.services is runtime.application.desktop
    assert window.publishing_page.controller is runtime.application.publishing
    window.close()
    application.processEvents()
    assert runtime.application.shutdown.state.is_complete


def test_folder_mappings_share_the_connected_account_repository(tmp_path):
    settings = local_settings(tmp_path)
    workspace = create_workspace(settings)
    services = ServiceContainer.build(settings)
    connected = services.social_accounts.add(
        workspace.id, None, "youtube", "connected-channel"
    )

    runtime = build_desktop_runtime(
        settings_loader=lambda *_: settings, workspace_id=workspace.id
    )

    mapping_service = runtime.application.folder_mappings
    assert mapping_service.accounts is runtime.services.social_accounts
    assert [item.id for item in mapping_service.accounts_for_mapping()] == [connected.id]


def test_bootstrap_connects_folder_vision_to_efficient_ollama(tmp_path):
    settings = local_settings(tmp_path)
    workspace = create_workspace(settings)
    runtime = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=workspace.id)

    workflow = runtime.application.folder_workflow
    assert workflow._vision_analysis._sampler.__class__.__name__ == "VideoFrameSampler"
    provider = runtime.application.ai_engine.provider_for("video_vision_metadata")
    assert provider.provider_id == "ollama"
    assert "moondream:latest" in provider.display_name
    assert workflow._reviews.__class__.__name__ == "FolderVideoReviewRepository"
    assert workflow._approved_renderer.__class__.__name__ == "ApprovedReviewRenderService"
    assert workflow._render_scheduler.__class__.__name__ == "ApprovedRenderSchedulingService"
    assert workflow._render_scheduler.scheduler.__class__.__name__ == "PublishingSchedulerService"
    assert workflow._render_scheduler.scheduler.preflight(None) is False
    assert workflow._youtube_pilot.__class__.__name__ == "FolderYouTubePilotPreparationService"
    assert workflow._youtube_pilot.accounts is runtime.services.social_accounts
    assert workflow._youtube_pilot.uploads is runtime.services.youtube_uploads
    assert workflow._private_pilot_upload.__class__.__name__ == "FolderPrivatePilotUploadService"
    assert workflow._private_pilot_upload.transport.__class__.__name__ == "GoogleApiYouTubeTransport"
    assert workflow._scheduled_private_uploads.__class__.__name__ == "FolderScheduledPrivateUploadService"
    assert workflow._scheduled_private_uploads.uploader is workflow._private_pilot_upload
    assert runtime.application.publishing.orchestrator.allow_dispatch is False
