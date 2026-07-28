from sqlalchemy import event

from app.database.models import Job
from app.database.session import create_database, create_session_factory
from app.repositories.publish_project_items import PublishProjectItemRepository
from app.repositories.publish_projects import PublishProjectRepository
from app.repositories.youtube_uploads import YouTubeUploadRepository
from app.services.publish_projects import (
    PublishProjectRequest,
    PublishProjectService,
    build_publish_project_data,
    build_youtube_upload_data,
    YouTubeSelection,
)


def make_request(platforms=None):
    return PublishProjectRequest(
        workspace_id="workspace-1",
        title="Cross-platform title",
        source_media_path="D:/media/video.mp4",
        description="Description",
        project_id="project-1",
        platforms=platforms or {
            "youtube": {
                "social_account_id": "youtube-account",
                "title": "YouTube title",
                "category_id": "22",
                "file_size_bytes": 42,
                "description": "YouTube description",
                "tags": ["one", "two"],
                "privacy_status": "private",
            }
        },
    )


def build_service(tmp_path):
    url = f"sqlite:///{tmp_path / 'orchestration.sqlite3'}"
    create_database(url)
    sessions = create_session_factory(url)
    projects = PublishProjectRepository(sessions)
    items = PublishProjectItemRepository(sessions)
    uploads = YouTubeUploadRepository(sessions)
    return PublishProjectService(sessions, projects, items, uploads), projects, items, uploads, sessions


def test_youtube_only_creation_persists_three_linked_rows(tmp_path):
    service, projects, items, uploads, _ = build_service(tmp_path)
    result = service.create_youtube_only(make_request())

    project = projects.get_by_id("workspace-1", result.publish_project.id)
    upload = uploads.get("workspace-1", result.uploads["youtube"][0].id)
    item = items.get_by_id(result.items[0].id)
    assert project and upload and item
    assert item.publish_project_id == project.id
    assert item.platform == "youtube"
    assert item.platform_upload_id == upload.id


def test_youtube_only_result_and_rows_match_pure_mappings(tmp_path):
    service, projects, _, uploads, _ = build_service(tmp_path)
    request = make_request()
    result = service.create_youtube_only(request)
    project = projects.get_by_id(request.workspace_id, result.publish_project.id)
    upload = uploads.get(request.workspace_id, result.uploads["youtube"][0].id)
    project_data = build_publish_project_data(request)
    upload_data = build_youtube_upload_data(request, YouTubeSelection.model_validate(request.platforms["youtube"]))

    assert all(getattr(project, key) == value for key, value in project_data.items())
    assert all(getattr(upload, key) == value for key, value in upload_data.items())
    assert result.publish_project.id and result.uploads["youtube"][0].id and result.items[0].id


def test_youtube_orchestration_owns_exactly_one_commit(tmp_path):
    service, _, _, _, sessions = build_service(tmp_path)
    commits = []

    def track_commit(session):
        commits.append(session)

    event.listen(sessions.class_, "after_commit", track_commit)
    try:
        service.create_youtube_only(make_request())
    finally:
        event.remove(sessions.class_, "after_commit", track_commit)
    assert len(commits) == 1


def test_youtube_orchestration_does_not_create_queue_jobs(tmp_path):
    service, _, _, _, sessions = build_service(tmp_path)
    service.create_youtube_only(make_request())
    with sessions() as session:
        assert session.query(Job).count() == 0


def test_non_youtube_or_multi_platform_requests_are_rejected_without_rows(tmp_path):
    service, projects, items, uploads, _ = build_service(tmp_path)
    selections = [
        {"facebook": {"social_account_id": "a", "caption": "caption"}},
        {"instagram": {"social_account_id": "a", "caption": "caption"}},
        {"tiktok": {"connected_account_id": "a"}},
        {
            "youtube": {"social_account_id": "a", "title": "title", "category_id": "22", "file_size_bytes": 1},
            "facebook": {"social_account_id": "b", "caption": "caption"},
        },
    ]
    for platforms in selections:
        try:
            service.create_youtube_only(make_request(platforms))
        except ValueError as error:
            assert "exactly one YouTube" in str(error)
        else:
            raise AssertionError("non-YouTube request was accepted")

    assert projects.list_for_workspace("workspace-1") == []
    assert uploads.list("workspace-1") == []
    assert items.count_for_project("not-created") == 0
