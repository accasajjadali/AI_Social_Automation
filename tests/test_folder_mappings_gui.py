from __future__ import annotations

from app.application.folder_mappings import FolderMappingsService
from app.application.folder_routing import FolderRoutingError
from app.gui.folder_mappings import FolderMappingsPage
from app.repositories.folder_routing import FolderRoutingRepository
from tests.test_folder_to_publish_persistence import _repository


def test_composed_service_uses_stable_ids_and_allows_explicit_shared_folder(tmp_path):
    _routing, sessions, _database = _repository(tmp_path)
    from app.repositories.accounts import AccountRepository
    from app.application.services import ChannelProfileService
    from app.repositories.channel_profiles import ChannelProfileRepository
    service = FolderMappingsService(FolderRoutingRepository(sessions), AccountRepository(sessions), ChannelProfileService(ChannelProfileRepository(sessions), "workspace-a"), "workspace-a")
    folder = service.create_folder(r"D:\Videos\Shared")
    first = service.create_mapping(folder_id=folder.id, account_id="account-a", channel_profile_id="profile-a")
    second = service.create_mapping(folder_id=folder.id, account_id="account-b", channel_profile_id="profile-a")
    assert {item.destination_identity for item in service.mappings()} == {"channel-a", "channel-b"}
    service.pause(first.id)
    assert next(item for item in service.mappings() if item.id == first.id).enabled is False
    assert next(item for item in service.mappings() if item.id == second.id).enabled is True


def test_page_keeps_id_data_and_shows_sanitized_failure():
    from PySide6.QtWidgets import QApplication
    class Service:
        def folders(self): return ()
        def accounts_for_mapping(self): return ()
        def profiles_for_mapping(self): return ()
        def mappings(self): return ()
        def create_folder(self, _path): raise FolderRoutingError("token should not be shown")
    application = QApplication.instance() or QApplication([])
    page = FolderMappingsPage(Service(), confirm_retire=lambda: True)
    page.folder_path.setText(r"D:\Videos\A"); page.add_source_folder()
    assert page.message.text() == "Source folder could not be added. Check the folder and try again."
    page.deleteLater(); application.processEvents()


def test_recreating_a_retired_mapping_restores_it_with_the_new_schedule(tmp_path):
    _routing, sessions, _database = _repository(tmp_path)
    from app.repositories.accounts import AccountRepository
    from app.application.services import ChannelProfileService
    from app.repositories.channel_profiles import ChannelProfileRepository
    service = FolderMappingsService(
        FolderRoutingRepository(sessions),
        AccountRepository(sessions),
        ChannelProfileService(ChannelProfileRepository(sessions), "workspace-a"),
        "workspace-a",
    )
    folder = service.create_folder(r"D:\\Videos\\TikTok")
    original = service.create_mapping(
        folder_id=folder.id, account_id="account-a", channel_profile_id="profile-a"
    )
    service.retire(original.id)
    schedule = {
        "schedule_policy": {
            "timezone": "America/Los_Angeles",
            "slots": ["17:00", "19:00"],
            "execution_mode": "platform_native",
            "missed_slots": "skip",
        }
    }

    restored = service.create_mapping(
        folder_id=folder.id,
        account_id="account-a",
        channel_profile_id="profile-a",
        configuration=schedule,
    )

    assert restored.id == original.id
    assert restored.enabled is True
    assert restored.configuration == schedule
    assert [item.id for item in service.mappings()] == [original.id]
