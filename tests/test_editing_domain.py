from dataclasses import FrozenInstanceError

import pytest

from app.database.models import MediaAsset
from app.domain.editing import Clip, ExportProfile, Marker, MediaReference, Project, Timeline, Track, TrackType


def media_asset():
    return MediaAsset(id="asset", workspace_id="workspace")


def test_editing_entities_construct_with_stable_relationships():
    asset = media_asset()
    reference = MediaReference(asset)
    clip = Clip(reference, timeline_start=2.0, source_in=1.0, source_out=5.0)
    track = Track("Video 1", TrackType.VIDEO, [clip])
    timeline = Timeline(24.0, 60.0, [track])
    project = Project("Demo", timeline)
    assert reference.asset is asset and track.clips == (clip,) and timeline.tracks == (track,) and project.timeline is timeline
    assert project.id and track.id and clip.id and project.created_at.tzinfo is not None


def test_entities_and_public_collections_are_immutable():
    clip = Clip(MediaReference(media_asset()), 0, 0, 1)
    track = Track("Audio 1", TrackType.AUDIO, [clip])
    timeline = Timeline(30, 10, [track])
    with pytest.raises(FrozenInstanceError):
        clip.timeline_start = 1
    with pytest.raises(FrozenInstanceError):
        timeline.tracks = ()
    assert isinstance(track.clips, tuple) and isinstance(timeline.tracks, tuple)


@pytest.mark.parametrize("track_type", [TrackType.VIDEO, TrackType.AUDIO, TrackType.SUBTITLE])
def test_track_types_are_supported(track_type):
    assert Track("Track", track_type).track_type is track_type


def test_marker_and_export_profile_defaults_and_values():
    assert Marker(2.5).label is None
    profile = ExportProfile("HD", 1920, 1080, 30, 8_000_000)
    assert (profile.width, profile.height, profile.fps, profile.bitrate) == (1920, 1080, 30, 8_000_000)


@pytest.mark.parametrize("factory", [
    lambda: MediaReference("not-an-asset"),
    lambda: Clip("not-a-reference", 0, 0, 1),
    lambda: Track("Track", "VIDEO"),
    lambda: Timeline(0, 1),
    lambda: Timeline(24, -1),
    lambda: Project("", Timeline(24, 0)),
    lambda: Marker(-1),
    lambda: ExportProfile("bad", 0, 1080, 30, 1),
])
def test_entity_type_and_value_validation(factory):
    with pytest.raises((TypeError, ValueError)):
        factory()


def test_relationship_collections_reject_wrong_entity_types():
    with pytest.raises(TypeError):
        Track("Track", TrackType.VIDEO, ["clip"])
    with pytest.raises(TypeError):
        Timeline(24, 1, ["track"])
