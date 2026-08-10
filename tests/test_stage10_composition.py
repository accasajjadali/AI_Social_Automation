import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.application.channel_profiles import ChannelProfile
from app.application.metadata_models import MetadataOutputType, MetadataRequest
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


def test_composed_profile_pages_keep_persistence_and_studio_selector_in_sync(tmp_path):
    settings = settings_for(tmp_path); workspace = workspace_for(settings)
    runtime = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=workspace.id)
    QApplication.instance() or QApplication([])
    window = MainWindow(container=runtime.application, rename_provider=lambda _: None, confirm_delete=lambda: True)
    profiles = window.channel_profiles_page; studio = window.metadata_studio_page
    assert profiles.controller.service is studio.profiles
    assert studio.service.profiles is runtime.application.channel_profile_repository

    profiles.name.setText("Original"); profiles.save()
    original = runtime.application.channel_profiles.list()[0]
    profiles.table.selectRow(0); profiles.duplicate()
    stored = runtime.application.channel_profiles.list()
    duplicate = next(item for item in stored if item.id != original.id)
    assert studio.profile.findData(original.id) >= 0 and studio.profile.findData(duplicate.id) >= 0

    duplicate_row = next(row for row in range(profiles.table.rowCount()) if profiles.table.item(row, 0).data(256) == duplicate.id)
    profiles.table.selectRow(duplicate_row); profiles.set_default()
    assert studio.profile.currentData() == duplicate.id

    profiles.confirm_delete = lambda: True
    profiles.delete()
    assert runtime.application.channel_profiles.get(duplicate.id) is None
    assert runtime.application.channel_profiles.get(original.id) is not None
    assert studio.profile.findData(duplicate.id) == -1 and studio.profile.findData(original.id) >= 0

    def failed_delete(_profile_id):
        raise RuntimeError("internal database detail")
    original_row = next(row for row in range(profiles.table.rowCount()) if profiles.table.item(row, 0).data(256) == original.id)
    profiles.table.selectRow(original_row); profiles.controller.delete = failed_delete; profiles.delete()
    assert "internal" not in profiles.message.text().lower()
    assert runtime.application.channel_profiles.get(original.id) is not None
    window.close()


def test_default_change_notifies_studio_by_profile_id_without_overriding_ordinary_selection(tmp_path):
    settings = settings_for(tmp_path); workspace = workspace_for(settings)
    runtime = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=workspace.id)
    QApplication.instance() or QApplication([])
    window = MainWindow(container=runtime.application, rename_provider=lambda _: None, confirm_delete=lambda: True)
    profiles = window.channel_profiles_page; studio = window.metadata_studio_page
    first = runtime.application.channel_profiles.create(ChannelProfile(name="Profile A"))
    second = runtime.application.channel_profiles.create(ChannelProfile(name="Profile B"))
    runtime.application.channel_profiles.set_default(first.id); profiles.refresh(); studio.refresh_profiles()
    assert studio.profile.currentData() == first.id

    second_row = next(row for row in range(profiles.table.rowCount()) if profiles.table.item(row, 0).data(256) == second.id)
    profiles.table.selectRow(second_row); profiles.set_default()
    assert runtime.application.channel_profiles.get_default().id == second.id
    assert studio.profile.currentData() == second.id

    studio.profile.setCurrentIndex(studio.profile.findData(first.id)); studio.refresh_profiles()
    assert studio.profile.currentData() == first.id

    studio.refresh_profiles(second.id); profiles.table.selectRow(second_row); profiles.confirm_delete = lambda: True; profiles.delete()
    assert runtime.application.channel_profiles.get(second.id) is None
    assert studio.profile.currentData() == first.id

    runtime.application.channel_profiles.set_default(first.id); studio.refresh_profiles(first.id)
    original_set_default = profiles.controller.set_default
    profiles.controller.set_default = lambda _profile_id: (_ for _ in ()).throw(RuntimeError("unsafe internal detail"))
    first_row = next(row for row in range(profiles.table.rowCount()) if profiles.table.item(row, 0).data(256) == first.id)
    profiles.table.selectRow(first_row); profiles.set_default()
    assert runtime.application.channel_profiles.get_default().id == first.id
    assert studio.profile.currentData() == first.id
    assert "unsafe" not in profiles.message.text().lower()
    profiles.controller.set_default = original_set_default
    window.close()


def test_desktop_bootstrap_uses_offline_mock_for_metadata_without_credentials(tmp_path):
    settings = settings_for(tmp_path); workspace = workspace_for(settings)
    settings.ai.default_provider = None
    first = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=workspace.id)
    profile = first.application.channel_profiles.create(ChannelProfile(name="Offline profile"))
    QApplication.instance() or QApplication([])
    window = MainWindow(container=first.application, rename_provider=lambda _: None, confirm_delete=lambda: True)
    studio = window.metadata_studio_page
    studio.topic.setText("Offline topic")
    assert first.application.ai_engine.provider_for("metadata").provider_id == "mock"
    assert studio.provider_state.text() == "Provider: Mock — Available (Offline)"
    assert studio.generate_button.isEnabled()
    request = MetadataRequest(
        channel_profile_id=profile.id, topic="Offline topic", content_type="video",
        platforms=("youtube",), outputs=(MetadataOutputType.TITLE,),
    )
    result = first.application.metadata_generation.generate(request)
    assert result.provider_id == "mock" and result.values[MetadataOutputType.TITLE]
    window.close()
    restarted = build_desktop_runtime(settings_loader=lambda *_: settings, workspace_id=workspace.id)
    assert restarted.application.ai_engine.provider_for("metadata").provider_id == "mock"
    restarted.application.shutdown.shutdown()
