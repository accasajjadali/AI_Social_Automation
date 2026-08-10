from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text

from app.application.channel_profiles import ChannelProfile
from app.application.folder_routing import (
    DerivedFolderOutput,
    FolderAccountMapping,
    FolderAutomationRun,
    FolderRoutingError,
    MappingFileState,
    MappingSourceFile,
    SourceFolder,
)
from app.database.migrations import CURRENT_SCHEMA_VERSION
from app.database.models import SocialAccount, User, Workspace
from app.database.session import create_database, create_session_factory
from app.domain.publishing import PublishingPlatform
from app.repositories.channel_profiles import ChannelProfileRepository
from app.repositories.folder_routing import FolderRoutingRepository


def _repository(tmp_path):
    database = tmp_path / f"routing-{uuid4()}.sqlite3"
    url = f"sqlite:///{database.as_posix()}"
    create_database(url)
    sessions = create_session_factory(url)
    with sessions.begin() as session:
        session.add(User(id="user", username="user", email="user@example.test", password_hash="x"))
        session.flush()
        session.add_all((
            Workspace(id="workspace-a", name="A", slug="a", owner_user_id="user"),
            Workspace(id="workspace-b", name="B", slug="b", owner_user_id="user"),
        ))
        session.flush()
        session.add_all((
            SocialAccount(id="account-a", workspace_id="workspace-a", platform="youtube", account_name="A", display_name="Same name", account_identifier="channel-a"),
            SocialAccount(id="account-b", workspace_id="workspace-a", platform="youtube", account_name="B", display_name="Same name", account_identifier="channel-b"),
        ))
    profiles = ChannelProfileRepository(sessions)
    profiles.create("workspace-a", ChannelProfile(id="profile-a", name="Profile A", platform="youtube"))
    return FolderRoutingRepository(sessions), sessions, database


def _folder(workspace: str, identifier: str, path: str) -> SourceFolder:
    return SourceFolder(identifier, workspace, path, identifier)


def _mapping(folder_id: str, account_id: str, identity: str, identifier: str) -> FolderAccountMapping:
    return FolderAccountMapping(
        identifier, "workspace-a", folder_id, account_id, PublishingPlatform.YOUTUBE,
        identity, "profile-a", {"schedule": "morning", "aspect_ratio": "9:16"}, True,
    )


def test_mapping_is_explicit_many_to_many_and_stable_identity_scoped(tmp_path):
    repository, _sessions, _database = _repository(tmp_path)
    repository.create_folder(_folder("workspace-a", "folder-a", r"D:\Videos\A"))
    repository.create_folder(_folder("workspace-a", "folder-b", r"D:\Videos\B"))
    first = repository.create_mapping(_mapping("folder-a", "account-a", "channel-a", "mapping-a"))
    second = repository.create_mapping(_mapping("folder-b", "account-b", "channel-b", "mapping-b"))
    shared = repository.create_mapping(_mapping("folder-a", "account-b", "channel-b", "mapping-shared"))

    assert {item.id for item in repository.list_mappings("workspace-a")} == {first.id, second.id, shared.id}
    assert repository.get_mapping("workspace-a", first.id).configuration == {"aspect_ratio": "9:16", "schedule": "morning"}
    with pytest.raises(FolderRoutingError, match="identity"):
        repository.create_mapping(_mapping("folder-a", "account-a", "channel-b", "wrong-identity"))


def test_source_fingerprint_is_idempotent_per_mapping_but_not_across_explicit_mappings(tmp_path):
    repository, _sessions, _database = _repository(tmp_path)
    repository.create_folder(_folder("workspace-a", "folder", r"D:\Videos\Shared"))
    repository.create_mapping(_mapping("folder", "account-a", "channel-a", "mapping-a"))
    repository.create_mapping(_mapping("folder", "account-b", "channel-b", "mapping-b"))
    source = MappingSourceFile("file-a", "workspace-a", "mapping-a", "sha256:video", r"D:\Videos\Shared\one.mp4")
    assert repository.get_or_create_source_file(source) == source
    assert repository.get_or_create_source_file(source).id == "file-a"
    other = repository.get_or_create_source_file(MappingSourceFile("file-b", "workspace-a", "mapping-b", "sha256:video", r"D:\Videos\Shared\one.mp4"))
    assert other.id == "file-b"
    assert {item.id for item in repository.list_source_files("workspace-a", "mapping-a")} == {"file-a"}
    assert {item.id for item in repository.list_source_files("workspace-a", "mapping-b")} == {"file-b"}


def test_pause_retire_transitions_and_restart_preserve_history(tmp_path):
    repository, sessions, database = _repository(tmp_path)
    repository.create_folder(_folder("workspace-a", "folder", r"D:\Videos\A"))
    repository.create_mapping(_mapping("folder", "account-a", "channel-a", "mapping"))
    source = repository.get_or_create_source_file(MappingSourceFile("file", "workspace-a", "mapping", "fingerprint", r"D:\Videos\A\one.mp4"))
    assert repository.transition_source_file("workspace-a", source.id, MappingFileState.QUEUED).state is MappingFileState.QUEUED
    assert repository.transition_source_file("workspace-a", source.id, MappingFileState.PROCESSING).state is MappingFileState.PROCESSING
    assert repository.transition_source_file("workspace-a", source.id, MappingFileState.RENDERED).state is MappingFileState.RENDERED
    repository.create_run(FolderAutomationRun("run", "workspace-a", "mapping"))
    repository.create_output(DerivedFolderOutput("output", "workspace-a", "mapping", source.id, r"D:\Managed\one.mp4", "output-hash"))
    repository.retire_mapping("workspace-a", "mapping")
    with pytest.raises(FolderRoutingError, match="paused or retired"):
        repository.get_or_create_source_file(MappingSourceFile("later", "workspace-a", "mapping", "later-fingerprint", r"D:\Videos\A\later.mp4"))

    restarted = FolderRoutingRepository(create_session_factory(f"sqlite:///{database.as_posix()}"))
    assert restarted.get_mapping("workspace-a", "mapping") is not None
    assert restarted.list_mappings("workspace-a", include_retired=True)[0].enabled is False
    assert restarted.list_source_files("workspace-a", "mapping")[0].state is MappingFileState.RENDERED
    assert restarted.list_runs("workspace-a", "mapping")[0].id == "run"
    assert restarted.list_outputs("workspace-a", "mapping")[0].id == "output"


def test_workspace_and_foreign_key_validation_rollback_without_partial_mapping(tmp_path):
    repository, sessions, _database = _repository(tmp_path)
    repository.create_folder(_folder("workspace-a", "folder", r"D:\Videos\A"))
    with pytest.raises(FolderRoutingError, match="identity"):
        repository.create_mapping(_mapping("folder", "account-a", "wrong", "bad"))
    assert repository.list_mappings("workspace-a") == ()
    with pytest.raises(FolderRoutingError, match="workspace"):
        repository.create_mapping(FolderAccountMapping("cross", "workspace-b", "folder", "account-a", "youtube", "channel-a"))
    assert repository.list_mappings("workspace-a") == ()

    # The repository validates ownership before persistence; the schema also
    # declares FKs for SQLite deployments that enable enforcement.
    assert {foreign_key["referred_table"] for foreign_key in inspect(sessions.kw["bind"]).get_foreign_keys("folder_account_mappings")} >= {"folder_sources", "social_accounts", "workspaces"}


def test_unsafe_configuration_and_invalid_transition_fail_closed(tmp_path):
    repository, _sessions, _database = _repository(tmp_path)
    repository.create_folder(_folder("workspace-a", "folder", r"D:\Videos\A"))
    with pytest.raises(FolderRoutingError, match="unsafe"):
        FolderAccountMapping("unsafe", "workspace-a", "folder", "account-a", "youtube", "channel-a", configuration={"token": "not-allowed"})
    with pytest.raises(FolderRoutingError, match="unsafe"):
        FolderAccountMapping("nested-unsafe", "workspace-a", "folder", "account-a", "youtube", "channel-a", configuration={"styles": [{"refresh_token": "not-allowed"}]})
    repository.create_mapping(_mapping("folder", "account-a", "channel-a", "mapping"))
    source = repository.get_or_create_source_file(MappingSourceFile("file", "workspace-a", "mapping", "fingerprint", r"D:\Videos\A\one.mp4"))
    with pytest.raises(FolderRoutingError, match="transition"):
        repository.transition_source_file("workspace-a", source.id, MappingFileState.PUBLISHED)


def test_version_two_database_upgrades_additively_to_folder_routing_schema(tmp_path):
    database = tmp_path / "legacy-v2.sqlite3"
    url = f"sqlite:///{database.as_posix()}"
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE application_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"))
        connection.execute(text("INSERT INTO application_migrations VALUES (2, CURRENT_TIMESTAMP)"))
        connection.execute(text("CREATE TABLE workspaces (id VARCHAR(36) PRIMARY KEY, name VARCHAR(128), slug VARCHAR(128), owner_user_id VARCHAR(36), is_active BOOLEAN, created_at DATETIME, updated_at DATETIME)"))
        connection.execute(text("CREATE TABLE social_accounts (id VARCHAR(36) PRIMARY KEY, workspace_id VARCHAR(36), platform VARCHAR(32), account_name VARCHAR(128), display_name VARCHAR(128), account_identifier VARCHAR(255))"))
        connection.execute(text("CREATE TABLE channel_profiles (id VARCHAR(128) PRIMARY KEY, workspace_id VARCHAR(36), name VARCHAR(120), platform VARCHAR(32), profile_json TEXT, is_default BOOLEAN, created_at DATETIME, updated_at DATETIME)"))
    create_database(url)
    names = set(inspect(engine).get_table_names())
    assert {"folder_sources", "folder_account_mappings", "folder_source_files", "folder_automation_runs", "folder_derived_outputs"} <= names
    with engine.connect() as connection:
        assert connection.execute(text("SELECT MAX(version) FROM application_migrations")).scalar_one() == CURRENT_SCHEMA_VERSION
