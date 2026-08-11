import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.database.models import Base, MediaAsset
from app.domain.editing import Clip, FrameRate, MediaReference, Project, Timeline, Track, TrackType
from app.repositories.editing_projects import EditingProjectRepository


def test_project_repository_round_trips_exact_timing_and_ordering():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    with sessions.begin() as session:
        session.add(MediaAsset(id="asset", workspace_id="w", media_type="video", source_path="a.mp4", canonical_path="a.mp4", filename="a.mp4", extension=".mp4", file_size_bytes=1, content_hash="a" * 64))
    asset = sessions().get(MediaAsset, "asset")
    clip = Clip(MediaReference(asset), "1/3", "1/7", "5/7", "clip")
    project = Project("Film", Timeline(FrameRate(30000, 1001), "2/3", (Track("Video", TrackType.VIDEO, (clip,), "track"),)), "project")
    repository = EditingProjectRepository(sessions)
    repository.save(project, "w")
    loaded = repository.load("project")
    assert loaded.timeline.frame_rate == FrameRate(30000, 1001)
    assert loaded.timeline.tracks[0].clips[0].timeline_start == clip.timeline_start
    copied = repository.duplicate("project", "Copy")
    assert copied.id != project.id
    assert copied.timeline.tracks[0].clips[0].id != clip.id
    assert any(item.id == copied.id for item in repository.recent(2))


def test_repository_rename_delete_and_failed_save_roll_back():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    with sessions.begin() as session:
        session.add(MediaAsset(id="asset", workspace_id="w", media_type="video", source_path="a.mp4", canonical_path="a.mp4", filename="a.mp4", extension=".mp4", file_size_bytes=1, content_hash="b" * 64))
    asset = sessions().get(MediaAsset, "asset")
    project = Project("Original", Timeline(24, 1, (Track("Video", TrackType.VIDEO, (Clip(MediaReference(asset), 0, 0, 1, "clip"),), "track"),)), "project")
    repository = EditingProjectRepository(sessions); repository.save(project, "w")
    repository.rename("project", "Renamed")
    assert repository.load("project").name == "Renamed"
    invalid = Project("Bad", Timeline(24, 1, (Track("One", TrackType.VIDEO, (), "same"), Track("Two", TrackType.AUDIO, (), "same"))), "project")
    with pytest.raises(IntegrityError): repository.save(invalid, "w")
    assert repository.load("project").name == "Renamed"
    repository.delete("project")
    assert repository.load("project") is None
