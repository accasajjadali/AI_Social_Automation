import pytest

from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.domain.publishing import (
    Caption,
    Hashtag,
    Hashtags,
    PostDraft,
    PublicationStatus,
    PublicationAttempt,
    PublicationResult,
    PublishingAccountReference,
    PublishingDomainError,
    PublishingPlatform,
    SelectedMediaReference,
    SelectedPlatforms,
    ScheduledPublication,
)


@pytest.mark.parametrize("platform", tuple(PublishingPlatform))
def test_platform_has_stable_canonical_parse_and_serialization(platform):
    assert PublishingPlatform.parse(platform.value) is platform
    assert platform.to_persisted() == platform.value
    assert PublishingPlatform(platform.value) == platform


@pytest.mark.parametrize("status", tuple(PublicationStatus))
def test_status_has_stable_canonical_parse_and_serialization(status):
    assert PublicationStatus.parse(status.value) is status
    assert status.to_persisted() == status.value
    assert PublicationStatus(status.value) == status


@pytest.mark.parametrize("value", ("Facebook", "x", "", None, 1))
def test_platform_rejects_noncanonical_and_unknown_values_without_default(value):
    with pytest.raises(PublishingDomainError, match="Unsupported publishing platform"):
        PublishingPlatform.parse(value)


@pytest.mark.parametrize("value", ("waiting", "published ", "", None, 1))
def test_status_rejects_noncanonical_and_unknown_values_without_default(value):
    with pytest.raises(PublishingDomainError, match="Unsupported publication status"):
        PublicationStatus.parse(value)


def test_publishing_value_module_has_no_qt_network_or_credential_dependencies():
    source = __import__("app.domain.publishing", fromlist=["__file__"]).__file__
    text = open(source, encoding="utf-8").read().lower()
    assert "import pyside" not in text and "import requests" not in text and "from app.security" not in text


@pytest.mark.parametrize("platform", tuple(PublishingPlatform))
def test_account_reference_round_trips_every_supported_platform_without_credentials(platform):
    reference = PublishingAccountReference("account-01", platform)
    serialized = reference.to_dict()
    assert PublishingAccountReference.from_dict(serialized) == reference
    assert serialized == {"account_id": "account-01", "platform": platform.value}
    assert not {"access_token", "refresh_token", "password", "client_secret", "oauth"} & set(serialized)


@pytest.mark.parametrize("identifier", ("", "   ", "\t"))
def test_account_reference_rejects_blank_identity_without_generating_one(identifier):
    with pytest.raises(PublishingDomainError, match="account identifier"):
        PublishingAccountReference(identifier, PublishingPlatform.YOUTUBE)


@pytest.mark.parametrize("value", ({}, {"account_id": "a"}, {"account_id": "a", "platform": "youtube", "extra": "x"}, {"account_id": "a", "platform": "YouTube"}))
def test_account_reference_strictly_rejects_malformed_or_noncanonical_input(value):
    with pytest.raises(PublishingDomainError):
        PublishingAccountReference.from_dict(value)


def test_selected_media_reference_preserves_path_with_spaces_without_filesystem_access(tmp_path, monkeypatch):
    path = tmp_path / "media folder" / "video clip.mp4"
    monkeypatch.setattr(Path, "exists", lambda _path: (_ for _ in ()).throw(AssertionError("filesystem access")))
    reference = SelectedMediaReference("media-01", path)
    assert reference.local_path == path
    assert SelectedMediaReference.from_dict(reference.to_dict()) == reference
    assert reference.to_dict() == {"media_id": "media-01", "local_path": str(path)}


@pytest.mark.parametrize("media_id,path", (("", "video.mp4"), ("  ", "video.mp4"), ("media", ""), ("media", " \t "), ("media", None), ("media", 1)))
def test_selected_media_reference_rejects_blank_or_malformed_identity_and_path(media_id, path):
    with pytest.raises(PublishingDomainError):
        SelectedMediaReference(media_id, path)


@pytest.mark.parametrize("value", ({}, {"media_id": "m"}, {"media_id": "m", "local_path": "x", "extra": "x"}, {"media_id": "m", "local_path": 1}))
def test_selected_media_reference_strictly_rejects_malformed_parsed_input(value):
    with pytest.raises(PublishingDomainError):
        SelectedMediaReference.from_dict(value)


def test_caption_preserves_exact_text_including_whitespace_and_allows_empty():
    caption = Caption("  exact\ncaption  ")
    assert Caption.from_persisted(caption.to_persisted()) == caption
    assert Caption("").to_persisted() == ""
    with pytest.raises(PublishingDomainError):
        Caption.from_persisted(None)


@pytest.mark.parametrize("tag", ("nature", "two_words", "Café"))
def test_hashtag_round_trips_without_display_hash(tag):
    value = Hashtag(tag)
    assert Hashtag.from_persisted(value.to_persisted()) == value


@pytest.mark.parametrize("tag", ("", "  ", "two words", "#nature", None, 1))
def test_hashtag_rejects_ambiguous_or_malformed_text(tag):
    with pytest.raises(PublishingDomainError):
        Hashtag.from_persisted(tag)


def test_hashtag_collection_is_ordered_immutable_and_duplicate_free():
    values = Hashtags((Hashtag("zebra"), Hashtag("art")))
    assert values.values == (Hashtag("art"), Hashtag("zebra"))
    assert Hashtags.from_persisted(values.to_persisted()) == values
    with pytest.raises(PublishingDomainError, match="Duplicate"):
        Hashtags((Hashtag("art"), Hashtag("art")))
    with pytest.raises(Exception):
        values.values = ()


def test_selected_platforms_are_nonempty_strict_ordered_and_round_trip():
    values = SelectedPlatforms((PublishingPlatform.YOUTUBE, PublishingPlatform.FACEBOOK))
    assert values.values == (PublishingPlatform.FACEBOOK, PublishingPlatform.YOUTUBE)
    assert SelectedPlatforms.from_persisted(values.to_persisted()) == values
    with pytest.raises(PublishingDomainError):
        SelectedPlatforms(())
    with pytest.raises(PublishingDomainError):
        SelectedPlatforms((PublishingPlatform.YOUTUBE, PublishingPlatform.YOUTUBE))
    with pytest.raises(PublishingDomainError):
        SelectedPlatforms(("youtube",))
    with pytest.raises(Exception):
        values.values = ()


def _draft(path=Path("media folder/video clip.mp4")):
    return PostDraft(
        SelectedMediaReference("media-1", path), Caption("caption"),
        Hashtags((Hashtag("nature"), Hashtag("art"))),
        SelectedPlatforms((PublishingPlatform.YOUTUBE, PublishingPlatform.INSTAGRAM)),
    )


def test_post_draft_round_trips_exactly_without_account_or_credential_fields(monkeypatch):
    monkeypatch.setattr(Path, "exists", lambda _path: (_ for _ in ()).throw(AssertionError("filesystem access")))
    draft = _draft(); serialized = draft.to_dict()
    assert PostDraft.from_dict(serialized) == draft
    assert set(serialized) == {"media", "caption", "hashtags", "platforms"}
    assert "account" not in serialized and not {"token", "secret", "credential"} & set(serialized)


@pytest.mark.parametrize("value", (
    {},
    {"media": {}, "caption": "", "hashtags": (), "platforms": ("youtube",)},
    {"media": {"media_id": "m", "local_path": "x"}, "caption": None, "hashtags": (), "platforms": ("youtube",)},
    {"media": {"media_id": "m", "local_path": "x"}, "caption": "", "hashtags": ("art", "art"), "platforms": ("youtube",)},
    {"media": {"media_id": "m", "local_path": "x"}, "caption": "", "hashtags": (), "platforms": ("youtube", "youtube")},
    {"media": {"media_id": "m", "local_path": "x"}, "caption": "", "hashtags": (), "platforms": ("youtube",), "extra": "x"},
))
def test_post_draft_rejects_malformed_or_duplicate_parsed_data(value):
    with pytest.raises(PublishingDomainError):
        PostDraft.from_dict(value)


def test_post_draft_rejects_raw_nested_values_and_is_immutable():
    with pytest.raises(PublishingDomainError):
        PostDraft(None, Caption(""), Hashtags(), SelectedPlatforms((PublishingPlatform.YOUTUBE,)))
    draft = _draft()
    with pytest.raises(Exception):
        draft.caption = Caption("other")


def _zoned_timestamp():
    return datetime(2030, 6, 1, 9, 30, tzinfo=ZoneInfo("America/Los_Angeles"))


def test_scheduled_publication_preserves_exact_zoned_one_time_definition_and_round_trips():
    scheduled = ScheduledPublication("schedule-1", _draft(), _zoned_timestamp(), "America/Los_Angeles")
    assert ScheduledPublication.from_dict(scheduled.to_dict()) == scheduled
    assert ScheduledPublication("schedule-2", _draft(), _zoned_timestamp(), "America/Los_Angeles", False).enabled is False


@pytest.mark.parametrize("identifier", ("", " ", "\t"))
def test_scheduled_publication_rejects_blank_id_without_generation(identifier):
    with pytest.raises(PublishingDomainError):
        ScheduledPublication(identifier, _draft(), _zoned_timestamp(), "America/Los_Angeles")


@pytest.mark.parametrize("timestamp,zone", (
    (datetime(2030, 6, 1, 9, 30), "America/Los_Angeles"),
    (datetime(2030, 6, 1, 9, 30, tzinfo=timezone.utc), "America/Los_Angeles"),
    (datetime(2030, 6, 1, 9, 30, tzinfo=ZoneInfo("UTC")), "Not/AZone"),
    (datetime(2030, 11, 3, 1, 30, tzinfo=ZoneInfo("America/Los_Angeles")), "America/Los_Angeles"),
))
def test_scheduled_publication_rejects_naive_mismatched_invalid_or_ambiguous_time(timestamp, zone):
    with pytest.raises(PublishingDomainError):
        ScheduledPublication("schedule", _draft(), timestamp, zone)


@pytest.mark.parametrize("value", (
    {},
    {"scheduled_publication_id": "s", "draft": _draft().to_dict(), "scheduled_at": "2030-06-01 09:30:00", "timezone_name": "America/Los_Angeles", "enabled": True},
    {"scheduled_publication_id": "s", "draft": _draft().to_dict(), "scheduled_at": _zoned_timestamp().isoformat(), "timezone_name": "America/Los_Angeles", "enabled": "true"},
))
def test_scheduled_publication_rejects_malformed_parsed_data(value):
    with pytest.raises(PublishingDomainError):
        ScheduledPublication.from_dict(value)


@pytest.mark.parametrize("platform", tuple(PublishingPlatform))
def test_publication_attempt_round_trips_all_platforms_with_exact_aware_timestamp(platform):
    attempt = PublicationAttempt("attempt-1", "schedule-1", platform, 1, datetime(2030, 1, 1, 12, tzinfo=timezone.utc))
    assert PublicationAttempt.from_dict(attempt.to_dict()) == attempt


@pytest.mark.parametrize("number", (0, -1, True, 1.5))
def test_publication_attempt_rejects_nonpositive_or_malformed_number(number):
    with pytest.raises(PublishingDomainError):
        PublicationAttempt("attempt", "schedule", PublishingPlatform.YOUTUBE, number, datetime(2030, 1, 1, tzinfo=timezone.utc))


@pytest.mark.parametrize("status,external,error_code,error_message", (
    (PublicationStatus.PUBLISHED, "external-1", None, None),
    (PublicationStatus.FAILED, None, "rejected", "Media is not accepted"),
    (PublicationStatus.CANCELLED, None, None, None),
))
def test_publication_result_round_trips_valid_terminal_states(status, external, error_code, error_message):
    result = PublicationResult("attempt-1", status, datetime(2030, 1, 1, tzinfo=timezone.utc), external, error_code, error_message)
    assert PublicationResult.from_dict(result.to_dict()) == result


@pytest.mark.parametrize("status,external,error_code,error_message", (
    (PublicationStatus.QUEUED, None, None, None),
    (PublicationStatus.PUBLISHED, None, "error", None),
    (PublicationStatus.FAILED, None, None, None),
    (PublicationStatus.FAILED, "external", "error", None),
    (PublicationStatus.CANCELLED, None, None, "error"),
    (PublicationStatus.FAILED, None, None, "Traceback: secret"),
))
def test_publication_result_rejects_incompatible_or_unsafe_terminal_data(status, external, error_code, error_message):
    with pytest.raises(PublishingDomainError):
        PublicationResult("attempt", status, datetime(2030, 1, 1, tzinfo=timezone.utc), external, error_code, error_message)
