from datetime import datetime

import pytest
from sqlalchemy import create_engine, inspect, text

from app.application.folder_routing import FolderAccountMapping, MappingSourceFile, SourceFolder
from app.application.folder_workflow import FolderWorkflowController, FolderWorkflowError
from app.application.video_vision_analysis import VideoVisionDraft
from app.database.migrations import CURRENT_SCHEMA_VERSION, apply_migrations
from app.database.models import FolderSourceFileRecord, FolderVideoReviewRecord, SocialAccount, User, Workspace
from app.database.session import create_database, create_session_factory
from app.domain.publishing import PublishingPlatform
from app.repositories.folder_routing import FolderRoutingRepository
from app.repositories.folder_video_reviews import FolderVideoReviewRepository, FolderVideoReviewRepositoryError


DRAFT = VideoVisionDraft("Summary", "Hook", "Title", "Description",
    ("one", "two", "three", "four", "five"), ("#One", "#Two", "#Three"), "Guidance")


class _Scanner: pass
class _Vision:
    def __init__(self, title="Generated"): self.title = title
    def analyze(self, path, *, channel_context):
        return VideoVisionDraft(DRAFT.summary, DRAFT.hook, self.title, DRAFT.description,
            DRAFT.tags, DRAFT.hashtags, DRAFT.edit_guidance)


def _setup(tmp_path):
    database = tmp_path / "reviews.sqlite3"; url = f"sqlite:///{database.as_posix()}"
    create_database(url); sessions = create_session_factory(url)
    with sessions.begin() as session:
        session.add(User(id="user", username="user", email="u@example.test", password_hash="x"))
        session.add_all((Workspace(id="wa", name="A", slug="a", owner_user_id="user"), Workspace(id="wb", name="B", slug="b", owner_user_id="user")))
        session.add_all((SocialAccount(id="aa", workspace_id="wa", platform="youtube", account_name="A", display_name="A", account_identifier="ca"), SocialAccount(id="ab", workspace_id="wa", platform="youtube", account_name="B", display_name="B", account_identifier="cb")))
    routing = FolderRoutingRepository(sessions)
    for mapping, account in (("ma", "aa"), ("mb", "ab")):
        routing.create_folder(SourceFolder(f"f-{mapping}", "wa", str(tmp_path / mapping), mapping))
        routing.create_mapping(FolderAccountMapping(mapping, "wa", f"f-{mapping}", account, PublishingPlatform.YOUTUBE, "ca" if account == "aa" else "cb"))
        routing.get_or_create_source_file(MappingSourceFile(f"s-{mapping}", "wa", mapping, f"fp-{mapping}", str(tmp_path / f"{mapping}.mp4")))
    reviews = FolderVideoReviewRepository(sessions)
    return database, sessions, routing, reviews


def _values(title="Title"):
    return {"summary": "Summary", "hook": "Hook", "title": title, "description": "Description",
        "tags": ["one", "two", "three", "four", "five"], "hashtags": ["#One", "#Two", "#Three"],
        "edit_guidance": "Guidance"}


def test_v9_migration_adds_durable_review_schema(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'v8.sqlite3').as_posix()}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE application_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"))
        for version in range(1, 9): connection.execute(text("INSERT INTO application_migrations VALUES (:v,CURRENT_TIMESTAMP)"), {"v": version})
    assert apply_migrations(engine) == CURRENT_SCHEMA_VERSION == 10
    columns = {item["name"] for item in inspect(engine).get_columns("folder_video_reviews")}
    assert {"workspace_id", "mapping_id", "source_file_id", "source_fingerprint", "tags_json", "hashtags_json", "approved", "approved_at", "created_at", "updated_at"} <= columns


def test_repository_round_trip_is_scoped_and_edit_atomically_revokes_approval(tmp_path):
    _database, _sessions, _routing, reviews = _setup(tmp_path)
    saved = reviews.save_draft("wa", "ma", "s-ma", DRAFT)
    assert saved.approved is False and isinstance(saved.created_at, datetime)
    approved = reviews.approve("wa", "ma", "s-ma", VideoVisionDraft.from_mapping(_values("Approved")))
    assert approved.approved and approved.approved_at is not None
    edited = reviews.save_draft("wa", "ma", "s-ma", VideoVisionDraft.from_mapping(_values("Edited")))
    assert not edited.approved and edited.approved_at is None and edited.draft.title == "Edited"
    for identity in (("wb", "ma", "s-ma"), ("wa", "mb", "s-ma"), ("wa", "ma", "s-mb")):
        with pytest.raises(FolderVideoReviewRepositoryError, match="unavailable"):
            reviews.get(*identity)


def test_changed_fingerprint_does_not_inherit_approval_and_invalid_json_is_sanitized(tmp_path):
    _database, sessions, _routing, reviews = _setup(tmp_path)
    reviews.approve("wa", "ma", "s-ma", DRAFT)
    with sessions.begin() as session:
        session.get(FolderSourceFileRecord, "s-ma").source_fingerprint = "replacement-fingerprint"
    assert reviews.get("wa", "ma", "s-ma") is None
    reviews.save_draft("wa", "ma", "s-ma", DRAFT)
    with sessions.begin() as session:
        review_id = session.scalar(text("SELECT id FROM folder_video_reviews WHERE source_file_id='s-ma'"))
        session.get(FolderVideoReviewRecord, review_id).tags_json = "not-json"
    with pytest.raises(FolderVideoReviewRepositoryError, match="invalid") as error:
        reviews.get("wa", "ma", "s-ma")
    assert "not-json" not in str(error.value)


def test_controller_restart_reconstructs_review_and_regeneration_revokes_approval(tmp_path):
    database, sessions, routing, reviews = _setup(tmp_path)
    first = FolderWorkflowController(routing, _Scanner(), "wa", vision_analysis=_Vision("First"), reviews=reviews)
    first.analyze("ma", "s-ma"); first.approve("ma", "s-ma", _values("Approved"))
    assert first.review("ma", "s-ma").approved

    restarted_sessions = create_session_factory(f"sqlite:///{database.as_posix()}")
    restarted = FolderWorkflowController(FolderRoutingRepository(restarted_sessions), _Scanner(), "wa",
        vision_analysis=_Vision("Regenerated"), reviews=FolderVideoReviewRepository(restarted_sessions))
    assert restarted.review("ma", "s-ma").draft.title == "Approved"
    regenerated = restarted.analyze("ma", "s-ma")
    assert regenerated.draft.title == "Regenerated" and not regenerated.approved


def test_controller_recovers_from_invalid_storage_with_safe_error(tmp_path):
    _database, sessions, routing, reviews = _setup(tmp_path)
    reviews.save_draft("wa", "ma", "s-ma", DRAFT)
    with sessions.begin() as session:
        session.execute(text("UPDATE folder_video_reviews SET hashtags_json='{}' WHERE source_file_id='s-ma'"))
    controller = FolderWorkflowController(routing, _Scanner(), "wa", reviews=reviews)
    with pytest.raises(FolderWorkflowError, match="Regenerate") as error:
        controller.review("ma", "s-ma")
    assert "hashtags_json" not in str(error.value)
