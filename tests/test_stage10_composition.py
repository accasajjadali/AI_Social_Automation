import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.application.channel_profiles import ChannelProfile
from app.application.desktop_bootstrap import build_desktop_runtime
from app.config import load_settings
from app.gui.main_window import MainWindow
from app.services.container import ServiceContainer


def settings_for(tmp_path):
    return load_settings(root=Path(tmp_path))


def workspace_for(settings):
    services = ServiceContainer.build(settings)
    user = services.users.create("owner", "owner@example.test", "local")
    return services.workspaces.create("Workspace", "workspace", user.id)


def test_bootstrap_composes_one_channel_profile_repository_and_reuses_ai_engine(tmp_path):
    settings = settings_for(tmp_path); workspace = workspace_for(settings)
    runtime = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=workspace.id)
    application = runtime.application
    assert application.channel_profile_repository is not None
    assert application.channel_profiles.repository is application.channel_profile_repository
    assert application.metadata_generation.profiles is application.channel_profile_repository
    assert application.metadata_generation.engine is application.ai_engine


def test_default_profile_persists_across_desktop_restart(tmp_path):
    settings = settings_for(tmp_path); workspace = workspace_for(settings)
    first = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=workspace.id)
    profile = first.application.channel_profiles.create(ChannelProfile(name="Primary"))
    first.application.channel_profiles.set_default(profile.id)
    first.application.shutdown.shutdown()
    second = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=workspace.id)
    assert second.application.channel_profiles.get_default().id == profile.id
    second.application.shutdown.shutdown()


def test_main_window_injects_and_registers_single_stage10_pages(tmp_path):
    settings = settings_for(tmp_path); workspace = workspace_for(settings)
    runtime = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=workspace.id)
    QApplication.instance() or QApplication([])
    window = MainWindow(container=runtime.application, rename_provider=lambda _: None, confirm_delete=lambda: False)
    names = [window.navigation.item(index).text() for index in range(window.navigation.count())]
    assert names.count("Channel Profiles") == 1 and names.count("AI Metadata Studio") == 1
    assert window.metadata_studio_page.service is runtime.application.metadata_generation
    assert window.metadata_studio_page.profiles is runtime.application.channel_profiles
    window.close()
    assert runtime.application.shutdown.state.is_complete
