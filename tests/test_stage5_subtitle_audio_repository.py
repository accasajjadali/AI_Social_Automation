import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database.models import Base, MediaAsset
from app.domain.editing import Clip, MediaReference, Project, Timeline, Track, TrackType
from app.repositories.editing_projects import EditingProjectRepository
from app.domain.editing.audio import AudioPlan, Fade
from app.domain.editing.subtitles import SubtitleCue, SubtitleTrack
from app.domain.editing.time import TimeValue
@pytest.fixture
def repository_with_clip():
 engine=create_engine("sqlite:///:memory:"); Base.metadata.create_all(engine); sessions=sessionmaker(bind=engine,expire_on_commit=False)
 with sessions.begin() as s:s.add(MediaAsset(id="asset",workspace_id="w",media_type="video",source_path="a.mp4",canonical_path="a.mp4",filename="a.mp4",extension=".mp4",file_size_bytes=1,content_hash="a"*64))
 asset=sessions().get(MediaAsset,"asset"); clip=Clip(MediaReference(asset),0,0,1,"clip"); track=Track("Subtitle",TrackType.SUBTITLE,(clip,),"track"); repository=EditingProjectRepository(sessions); repository.save(Project("P",Timeline(24,1,(track,)),"project"))
 return repository,"track","clip"
def test_subtitle_track_exact_round_trip(repository_with_clip):
 repository,track_id,_=repository_with_clip
 subtitles=SubtitleTrack((SubtitleCue("1/3","2/3","First"),SubtitleCue("3/4","1","Second")))
 repository.save_subtitles(track_id,subtitles)
 assert repository.load_subtitles(track_id).cues==subtitles.cues
def test_audio_plan_round_trip(repository_with_clip):
 repository,_,clip_id=repository_with_clip
 plan=AudioPlan(1.5,True,Fade(TimeValue("1/3"),TimeValue("1/6")),None,True,"music")
 repository.update_audio_plan(clip_id,plan); loaded=repository.load_audio_plan(clip_id)
 assert loaded.muted and loaded.fade_in.start==TimeValue("1/3") and loaded.normalize and loaded.duck_against=="music"
