import json
from types import SimpleNamespace

import pytest
from sqlalchemy import event

from app.database.models import Job
from app.database.session import create_database, create_session_factory
from app.config import load_settings
from app.repositories.facebook_uploads import FacebookUploadRepository
from app.repositories.instagram_uploads import InstagramUploadRepository
from app.repositories.publish_project_items import PublishProjectItemRepository
from app.repositories.publish_projects import PublishProjectRepository
from app.repositories.tiktok_uploads import TikTokUploadRepository
from app.repositories.youtube_uploads import YouTubeUploadRepository
from app.services.publish_projects import PublishProjectRequest, PublishProjectService, QueueFanOutError
from app.services.container import ServiceContainer


def request(platforms):
    return PublishProjectRequest(workspace_id="w", project_id="p", title="Project", description="Description", source_media_path="D:/media/video.mp4", platforms=platforms)


def selections(*platforms):
    data = {
        "youtube": {"social_account_id": "youtube-account", "title": "YouTube", "category_id": "22", "file_size_bytes": 12},
        "facebook": {"social_account_id": "facebook-account", "title": "Facebook", "caption": "Caption"},
        "instagram": {"social_account_id": "instagram-account", "caption": "Caption"},
        "tiktok": {"connected_account_id": "tiktok-account", "caption": "Caption", "privacy_level": "friends", "allow_comments": True, "user_confirmed": True, "music_usage_confirmed": True},
    }
    return {name: data[name] for name in platforms}


def services(tmp_path):
    url = f"sqlite:///{tmp_path/'orchestration.sqlite3'}"; create_database(url); sessions = create_session_factory(url)
    projects = PublishProjectRepository(sessions); items = PublishProjectItemRepository(sessions)
    youtube = YouTubeUploadRepository(sessions); facebook = FacebookUploadRepository(sessions); instagram = InstagramUploadRepository(sessions); tiktok = TikTokUploadRepository(sessions)
    return PublishProjectService(sessions, projects, items, youtube, facebook, instagram, tiktok), (projects, items, youtube, facebook, instagram, tiktok, sessions)


@pytest.mark.parametrize("platform", ["facebook", "instagram", "tiktok"])
def test_single_non_youtube_platforms_are_atomic_and_linked(tmp_path, platform):
    service, repos = services(tmp_path); projects, items, youtube, facebook, instagram, tiktok, _ = repos
    result = service.create(request(selections(platform)))
    upload = result.uploads[platform][0]; item = result.items[0]
    assert projects.get_by_id("w", result.publish_project.id) and item.publish_project_id == result.publish_project.id
    assert item.platform == platform and item.platform_upload_id == upload.id
    rows = {"youtube": youtube.list("w"), "facebook": facebook.list("w"), "instagram": instagram.list("w"), "tiktok": tiktok.list("w")}
    assert set(name for name, values in rows.items() if values) == {platform}


@pytest.mark.parametrize("platforms", [("youtube", "facebook"), ("instagram", "tiktok"), ("youtube", "facebook", "instagram"), ("youtube", "facebook", "instagram", "tiktok")])
def test_multi_platform_creation_is_ordered_atomic_and_has_one_commit(tmp_path, platforms):
    service, repos = services(tmp_path); projects, items, _, _, _, _, sessions = repos; commits = []
    listener = lambda session: commits.append(session); event.listen(sessions.class_, "after_commit", listener)
    try: result = service.create(request(selections(*platforms)))
    finally: event.remove(sessions.class_, "after_commit", listener)
    assert list(result.uploads) == list(platforms) and len(result.items) == len(platforms) and len(commits) == 1
    assert projects.list_for_workspace("w")[0].id == result.publish_project.id
    assert [item.platform for item in items.list_for_project(result.publish_project.id)] == list(platforms)


def test_mapping_failure_and_repository_failure_roll_back_everything(tmp_path, monkeypatch):
    service, repos = services(tmp_path); projects, items, youtube, facebook, _, _, _ = repos
    original = facebook.create
    monkeypatch.setattr(facebook, "create", lambda **kwargs: (_ for _ in ()).throw(RuntimeError("second failed")))
    with pytest.raises(RuntimeError): service.create(request(selections("youtube", "facebook")))
    assert projects.list_for_workspace("w") == [] and youtube.list("w") == [] and facebook.list("w") == [] and items.count_for_project("none") == 0
    monkeypatch.setattr(facebook, "create", original)
    monkeypatch.setattr("app.services.publish_projects.build_facebook_upload_data", lambda *a: (_ for _ in ()).throw(ValueError("mapping failed")))
    with pytest.raises(ValueError): service.create(request(selections("facebook")))
    assert projects.list_for_workspace("w") == []


def test_item_and_final_commit_failures_roll_back(tmp_path, monkeypatch):
    service, repos = services(tmp_path); projects, items, youtube, _, _, _, sessions = repos
    monkeypatch.setattr(items, "create", lambda **kwargs: (_ for _ in ()).throw(RuntimeError("item failed")))
    with pytest.raises(RuntimeError): service.create(request(selections("youtube")))
    assert projects.list_for_workspace("w") == [] and youtube.list("w") == []
    monkeypatch.undo()
    def fail_commit(session): raise RuntimeError("commit failed")
    event.listen(sessions.class_, "before_commit", fail_commit)
    try:
        with pytest.raises(RuntimeError): service.create(request(selections("youtube")))
    finally:
        event.remove(sessions.class_, "before_commit", fail_commit)
    assert projects.list_for_workspace("w") == [] and youtube.list("w") == []


def test_post_commit_queue_fanout_is_identifier_only_and_idempotent(tmp_path):
    service, repos = services(tmp_path); _, _, _, _, _, _, sessions = repos
    result = service.create(request(selections("youtube", "tiktok")))
    calls = []
    class Jobs:
        def list(self, *args, **kwargs): return [SimpleNamespace(id=item[0], payload_json=json.dumps(item[2])) for item in calls if item[1] == kwargs.get("job_type")]
    class Queue:
        def enqueue(self, user, workspace, job_type, payload, project=None): calls.append((f"job-{len(calls)+1}", job_type, payload)); return SimpleNamespace(id=calls[-1][0])
    service.queue, service.jobs = Queue(), Jobs(); workspace = SimpleNamespace(id="w"); user = SimpleNamespace(id="u")
    first = service.fan_out_queue(result, user, workspace)
    second = service.fan_out_queue(result, user, workspace)
    assert list(first["queued"]) == ["youtube", "tiktok"] and list(second["existing"]) == ["youtube", "tiktok"] and len(calls) == 2
    assert all(set(payload) == {"workspace_id", "social_account_id", f"{kind.split('_')[0]}_upload_id"} for _, kind, payload in calls)
    with sessions() as session: assert session.query(Job).count() == 0


def test_queue_failure_keeps_committed_rows_and_can_resume(tmp_path):
    service, repos = services(tmp_path); projects, _, youtube, facebook, _, _, _ = repos; result = service.create(request(selections("youtube", "facebook")))
    calls = []; failed_once = [False]
    class Jobs:
        def list(self, *args, **kwargs): return [SimpleNamespace(id=item[0], payload_json=json.dumps(item[2])) for item in calls if item[1] == kwargs.get("job_type")]
    class Queue:
        def enqueue(self, user, workspace, kind, payload, project=None):
            if kind == "facebook_upload_video" and not failed_once[0]:
                failed_once[0] = True
                raise RuntimeError("queue unavailable")
            calls.append((f"j{len(calls)}", kind, payload)); return SimpleNamespace(id=calls[-1][0])
    service.queue, service.jobs = Queue(), Jobs(); user = SimpleNamespace(id="u"); workspace = SimpleNamespace(id="w")
    with pytest.raises(QueueFanOutError) as error: service.fan_out_queue(result, user, workspace)
    assert "youtube" in error.value.result["queued"] and projects.get_by_id("w", result.publish_project.id) and youtube.get("w", result.uploads["youtube"][0].id) and facebook.get("w", result.uploads["facebook"][0].id)
    service.fan_out_queue(result, user, workspace); assert len(calls) == 2


def test_container_wires_publish_project_service_with_shared_session_factory(tmp_path):
    settings = load_settings(root=tmp_path).model_copy(update={"database_url": f"sqlite:///{tmp_path/'container.sqlite3'}"})
    container = ServiceContainer.build(settings)
    service = container.publish_project_service
    assert service.publish_projects is container.publish_projects
    assert service.publish_project_items is container.publish_project_items
    assert service.session_factory is container.publish_projects.sessions is container.youtube_uploads.sessions
    assert service.queue is container.queue and service.jobs is container.jobs
