from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.application.channel_profiles import (
    CapitalizationPreference,
    ChannelPlatform,
    ChannelProfile,
    ChannelProfiles,
    ContentType,
    EmojiPreference,
    HashtagRules,
    platform_defaults,
)
from app.application.services import ChannelProfileService
from app.database.migrations import CURRENT_SCHEMA_VERSION
from app.database.models import ChannelProfileRecord
from app.database.session import create_database, create_session_factory
from app.repositories.channel_profiles import ChannelProfileRepository, CorruptChannelProfileError
from sqlalchemy import create_engine, inspect, text


def test_profile_supports_complete_metadata_preferences_and_round_trips_deterministically():
    timestamp = datetime(2026, 8, 6, 12, 0, tzinfo=timezone.utc)
    profile = ChannelProfile(
        id="profile-1",
        name="Creator Channel",
        platform=ChannelPlatform.YOUTUBE_SHORTS,
        language="en-US",
        audience="New creators",
        geography=("United States", "Canada"),
        niche="Video education",
        brand_voice="Direct and practical",
        tone=("helpful", "energetic"),
        cta="Subscribe for more",
        content_types=(ContentType.SHORT_FORM_VIDEO,),
        hashtag_rules=HashtagRules(min_count=1, max_count=3, branded_hashtags=("CreatorTips",)),
        keywords=("editing", "workflow"),
        required_phrases=("Try this",),
        forbidden_phrases=("guaranteed",),
        emoji_preference=EmojiPreference.MINIMAL,
        capitalization_preference=CapitalizationPreference.SENTENCE_CASE,
        hooks=("Stop scrolling", "Three quick steps"),
        created_at=timestamp,
        updated_at=timestamp,
    )

    encoded = profile.to_json()
    assert encoded == profile.to_json()
    assert ChannelProfile.from_json(encoded) == profile
    assert ChannelProfile.from_dict(profile.to_dict()) == profile


def test_all_supported_platforms_have_safe_defaults():
    expected = {"youtube", "youtube_shorts", "facebook", "instagram", "tiktok", "linkedin", "x_twitter", "generic"}
    assert {platform.value for platform in ChannelPlatform} == expected
    for platform in ChannelPlatform:
        profile = platform_defaults(platform)
        assert profile.platform is platform
        assert profile.title_preferences.max_length > 0
        assert profile.description_preferences.max_length > 0


def test_platform_defaults_validate_an_explicit_name_and_are_fresh():
    with pytest.raises(ValidationError):
        platform_defaults(ChannelPlatform.YOUTUBE, name="   ")

    first = platform_defaults(ChannelPlatform.INSTAGRAM)
    second = platform_defaults(ChannelPlatform.INSTAGRAM)
    assert first.id != second.id
    assert first.hashtag_rules is not second.hashtag_rules
    assert first.title_preferences is not second.title_preferences


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "   "},
        {"name": "bad\nname"},
        {"id": "invalid id"},
        {"platform": "my_social_network"},
        {"hashtag_rules": {"min_count": -1}},
        {"hashtag_rules": {"min_count": 4, "max_count": 3}},
        {"title_preferences": {"min_length": 11, "max_length": 10}},
        {"title_preferences": {"max_length": 100_001}},
        {"description_preferences": {"max_length": 100_001}},
        {"content_types": ["video", "video"]},
    ],
)
def test_invalid_profile_values_are_rejected(changes):
    payload = {"name": "Valid"}
    payload.update(changes)
    with pytest.raises(ValidationError):
        ChannelProfile(**payload)


def test_validation_messages_do_not_echo_untrusted_values():
    secret = "secret-token-should-not-appear"
    with pytest.raises(ValidationError) as caught:
        ChannelProfile(name=secret + "\n")
    assert secret not in str(caught.value)

    with pytest.raises(ValueError) as platform_error:
        platform_defaults(secret)
    assert str(platform_error.value) == "Channel platform is unsupported."
    assert secret not in str(platform_error.value)


def test_collection_rejects_duplicate_ids_and_round_trips():
    first = ChannelProfile(id="same", name="First")
    second = ChannelProfile(id="same", name="Second")
    with pytest.raises(ValidationError, match="IDs must be unique"):
        ChannelProfiles(profiles=[first, second])

    profiles = ChannelProfiles(profiles=[first])
    assert ChannelProfiles.from_json(profiles.to_json()) == profiles


def test_mutable_defaults_are_not_shared():
    first = ChannelProfiles()
    second = ChannelProfiles()
    first.profiles.append(ChannelProfile(name="First"))
    assert second.profiles == []


def _profile_service(database, workspace="workspace-1"):
    url = f"sqlite:///{database.as_posix()}"
    return ChannelProfileService(ChannelProfileRepository(create_session_factory(url)), workspace)


@pytest.fixture(scope="module")
def profile_database(tmp_path_factory):
    database = tmp_path_factory.mktemp("stage10") / f"profiles-{uuid4()}.sqlite3"
    create_database(f"sqlite:///{database.as_posix()}")
    return database


def test_repository_service_crud_duplicate_default_and_restart(profile_database):
    service = _profile_service(profile_database, "crud-workspace")
    first = service.create(ChannelProfile(id="first", name="Alpha", platform="youtube"))
    second = service.create(ChannelProfile(id="second", name="Beta", platform="instagram"))
    assert service.get(first.id) == first
    assert [item.id for item in service.list()] == ["first", "second"]

    updated = service.update(first.model_copy(update={"name": "Alpha revised"}))
    assert updated.name == "Alpha revised"
    duplicate = service.duplicate(first.id, "Alpha copy")
    assert duplicate.id != first.id
    assert duplicate.name == "Alpha copy"
    assert service.set_default(second.id).id == second.id
    assert service.get_default().id == second.id

    restarted = _profile_service(profile_database, "crud-workspace")
    assert {item.id for item in restarted.list()} == {"first", "second", duplicate.id}
    assert restarted.get_default().id == second.id
    assert restarted.delete(second.id) is True
    assert restarted.get_default() is None
    assert restarted.delete("missing") is False


def test_profiles_are_workspace_scoped(profile_database):
    first = _profile_service(profile_database, "scope-one")
    second = _profile_service(profile_database, "scope-two")
    first.create(ChannelProfile(id="owned", name="Owned"))
    assert second.get("owned") is None
    assert second.list() == ()
    with pytest.raises(KeyError):
        second.set_default("owned")


def test_duplicate_validates_the_requested_name_before_writing(profile_database):
    service = _profile_service(profile_database, "duplicate-validation-workspace")
    service.create(ChannelProfile(id="duplicate-source", name="Source"))

    with pytest.raises(ValidationError):
        service.duplicate("duplicate-source", "   ")

    assert [profile.id for profile in service.list()] == ["duplicate-source"]


def test_corrupt_record_and_import_fail_safely_without_partial_writes(profile_database):
    service = _profile_service(profile_database, "corrupt-workspace")
    service.create(ChannelProfile(id="valid", name="Valid"))
    sessions = service.repository.sessions
    with sessions.begin() as session:
        row = session.get(ChannelProfileRecord, "valid")
        row.profile_json = '{"token":"must-not-be-accepted"}'
    with pytest.raises(CorruptChannelProfileError, match="Stored channel profile is invalid"):
        service.get("valid")

    payload = '{"profiles":[{"id":"new","name":"New"},{"id":"bad id","name":"Bad"}]}'
    with pytest.raises(ValueError):
        service.import_json(payload)
    assert service.get("new") is None


def test_version_one_database_is_upgraded_additively(tmp_path):
    database = tmp_path / f"legacy-{uuid4()}.sqlite3"
    url = f"sqlite:///{database.as_posix()}"
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE application_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"))
        connection.execute(text("INSERT INTO application_migrations VALUES (1, CURRENT_TIMESTAMP)"))
    create_database(url)
    assert inspect(engine).has_table("channel_profiles")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT MAX(version) FROM application_migrations")).scalar_one() == CURRENT_SCHEMA_VERSION


def test_new_schema_v2_startup_is_idempotent(tmp_path):
    database = tmp_path / f"new-{uuid4()}.sqlite3"
    url = f"sqlite:///{database.as_posix()}"
    create_database(url)
    create_database(url)
    engine = create_engine(url)
    with engine.connect() as connection:
        versions = connection.execute(text("SELECT version FROM application_migrations ORDER BY version")).scalars().all()
    assert versions == list(range(1, CURRENT_SCHEMA_VERSION + 1))
