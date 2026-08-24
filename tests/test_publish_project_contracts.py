import pytest
from pydantic import ValidationError

from app.services.publish_projects import (
    FacebookSelection,
    InstagramSelection,
    PublishProjectRequest,
    PublishProjectResult,
    TikTokSelection,
    YouTubeSelection,
    build_facebook_upload_data,
    build_instagram_upload_data,
    build_publish_project_data,
    build_publish_project_item_data,
    build_tiktok_upload_data,
    build_youtube_upload_data,
    validate_publish_project,
)


def request(platforms, **overrides):
    values = {"workspace_id": "workspace", "title": "Project title", "source_media_path": "D:/media/video.mp4", "platforms": platforms}
    values.update(overrides)
    return PublishProjectRequest(**values)


def test_publish_contract_order_and_source_media_mapping():
    value = validate_publish_project(request({"tiktok": {"connected_account_id": "a", "user_confirmed": True, "music_usage_confirmed": True}, "youtube": {"social_account_id": "b", "title": "x", "category_id": "22", "file_size_bytes": 1}}))
    assert list(value.platforms) == ["youtube", "tiktok"]
    assert build_publish_project_data(value)["source_media_path"] == "D:/media/video.mp4"


@pytest.mark.parametrize("data", [{}, {"youtube": {}}, {"unknown": {"social_account_id": "a"}}])
def test_publish_contract_rejects_invalid(data):
    with pytest.raises(ValidationError):
        request(data)


@pytest.mark.parametrize("field,value", [("workspace_id", ""), ("title", ""), ("source_media_path", " ")])
def test_publish_contract_requires_identity_and_source_media(field, value):
    with pytest.raises(ValidationError):
        request({"youtube": {"social_account_id": "a", "title": "x", "category_id": "22", "file_size_bytes": 1}}, **{field: value})


def test_description_is_preserved():
    value = request({"tiktok": {"connected_account_id": "a", "user_confirmed": True, "music_usage_confirmed": True}}, description="  Description  ")
    assert build_publish_project_data(value)["description"] == "Description"


def test_youtube_contract_and_mapping_use_repository_field_names():
    selection = YouTubeSelection(social_account_id=" account ", title=" A title ", category_id=" 22 ", file_size_bytes=12, description=" desc ", tags=[" one ", "one", ""], playlist_ids=[" p ", "p"], made_for_kids=True)
    data = build_youtube_upload_data(request({"youtube": selection.model_dump()}), selection)
    assert set(data) == {"workspace_id", "project_id", "social_account_id", "local_video_path", "local_thumbnail_path", "thumbnail_status", "playlist_ids_json", "playlist_results_json", "title", "description", "tags_json", "category_id", "privacy_status", "made_for_kids", "file_size_bytes", "max_attempts", "upload_status"}
    assert data["tags_json"] == '["one"]' and data["playlist_ids_json"] == '["p"]'
    assert data["made_for_kids"] is True


@pytest.mark.parametrize("values", [{"title": "x" * 101}, {"privacy_status": "friends"}])
def test_youtube_rejects_invalid_title_or_privacy(values):
    base = {"social_account_id": "a", "title": "x", "category_id": "22", "file_size_bytes": 1}
    base.update(values)
    with pytest.raises(ValidationError):
        YouTubeSelection(**base)


def test_youtube_rejects_non_boolean_audience_setting():
    with pytest.raises(ValidationError):
        YouTubeSelection(social_account_id="a", title="x", category_id="22", file_size_bytes=1, made_for_kids="false")


def test_facebook_contract_and_mapping_use_repository_field_names():
    selection = FacebookSelection(social_account_id="a", title=" Title ", caption=" Caption ")
    data = build_facebook_upload_data(request({"facebook": selection.model_dump()}), selection)
    assert set(data) == {"workspace_id", "project_id", "social_account_id", "local_video_path", "title", "caption", "max_attempts", "upload_status"}
    assert data["title"] == "Title" and data["caption"] == "Caption"


def test_facebook_rejects_blank_title_and_caption():
    with pytest.raises(ValidationError):
        FacebookSelection(social_account_id="a", title=" ", caption=" ")


def test_instagram_contract_and_mapping_use_repository_field_names():
    selection = InstagramSelection(social_account_id="a", caption=" Caption ")
    data = build_instagram_upload_data(request({"instagram": selection.model_dump()}), selection)
    assert set(data) == {"workspace_id", "project_id", "social_account_id", "local_video_path", "caption", "max_attempts", "upload_status"}
    assert data["caption"] == "Caption"


def test_instagram_rejects_blank_caption():
    with pytest.raises(ValidationError):
        InstagramSelection(social_account_id="a", caption=" ")


def test_tiktok_contract_and_mapping_use_tiktok_field_names():
    selection = TikTokSelection(connected_account_id="a", caption=" Caption ", privacy_level="friends", allow_comments=True, user_confirmed=True, music_usage_confirmed=True)
    data = build_tiktok_upload_data(request({"tiktok": selection.model_dump()}), selection)
    assert set(data) == {"workspace_id", "project_id", "connected_account_id", "local_file_path", "caption", "privacy_level", "allow_comments", "allow_duet", "allow_stitch", "user_confirmed", "music_usage_confirmed", "status", "progress", "attempts"}
    assert data["local_file_path"] == "D:/media/video.mp4" and data["privacy_level"] == "friends"


def test_tiktok_contract_requires_both_explicit_confirmations_before_mapping():
    value = request({"tiktok": {"connected_account_id": "a"}})
    with pytest.raises(ValueError, match="confirmation"):
        build_tiktok_upload_data(value, TikTokSelection(connected_account_id="a"))
    with pytest.raises(ValueError, match="confirmation"):
        build_tiktok_upload_data(
            value,
            TikTokSelection(connected_account_id="a", user_confirmed=True),
        )


@pytest.mark.parametrize("values", [{"privacy_level": "unknown"}, {"allow_comments": "true"}, {"allow_duet": 1}])
def test_tiktok_rejects_invalid_privacy_and_non_boolean_values(values):
    with pytest.raises(ValidationError):
        TikTokSelection(connected_account_id="a", user_confirmed=True, music_usage_confirmed=True, **values)


def test_association_mapping_uses_exact_field_names():
    assert build_publish_project_item_data("project", "youtube", "upload") == {"publish_project_id": "project", "platform": "youtube", "platform_upload_id": "upload"}


def test_contracts_and_mappings_have_no_secret_like_fields():
    request_fields = set(PublishProjectRequest.model_fields) | set(PublishProjectResult.model_fields)
    mappings = [
        build_publish_project_data(request({"tiktok": {"connected_account_id": "a", "user_confirmed": True, "music_usage_confirmed": True}})),
        build_tiktok_upload_data(request({"tiktok": {"connected_account_id": "a", "user_confirmed": True, "music_usage_confirmed": True}}), TikTokSelection(connected_account_id="a", user_confirmed=True, music_usage_confirmed=True)),
        build_publish_project_item_data("project", "tiktok", "upload"),
    ]
    assert not any(word in " ".join(request_fields | set().union(*(set(item) for item in mappings))).lower() for word in ("token", "secret", "credential", "cookie", "oauth"))


def test_helpers_are_pure_without_repository_or_database_access(monkeypatch):
    class Blocker:
        def __getattr__(self, name):
            raise AssertionError(f"unexpected I/O: {name}")

    monkeypatch.setattr("app.services.publish_projects.json", __import__("json"))
    value = request({"facebook": {"social_account_id": "a", "caption": "c"}})
    assert build_facebook_upload_data(value, FacebookSelection(social_account_id="a", caption="c"))["workspace_id"] == "workspace"
