import pytest
from app.application.folder_routing import FolderAccountMapping, MappingSourceFile, SourceFolder
from app.application.transcripts import Transcript, TranscriptSegment, TranscriptState
from app.domain.publishing import PublishingPlatform
from app.repositories.transcripts import TranscriptRepository
from tests.test_folder_to_publish_persistence import _repository

def test_transcript_roundtrip_idempotency_and_stale_source(tmp_path):
 repo,sessions,database=_repository(tmp_path);repo.create_folder(SourceFolder('folder','workspace-a',r'D:\Videos','Folder'));repo.create_mapping(FolderAccountMapping('mapping','workspace-a','folder','account-a',PublishingPlatform.YOUTUBE,'channel-a','profile-a'))
 source=repo.get_or_create_source_file(MappingSourceFile('file','workspace-a','mapping','hash-one',r'D:\Videos\one.mp4')); store=TranscriptRepository(sessions)
 transcript=Transcript('hash-one','en','hello',(TranscriptSegment(0,1,'hello',.9),),'fake')
 assert store.save_completed('workspace-a','mapping',source.id,None,transcript)==transcript
 assert store.save_completed('workspace-a','mapping',source.id,None,transcript)==transcript
 changed=Transcript('hash-two','en','new',(TranscriptSegment(0,1,'new'),),'fake');store.save_completed('workspace-a','mapping',source.id,None,changed)
 assert store.get_completed('workspace-a','mapping',source.id,'hash-one') is None
 assert TranscriptRepository(__import__('app.database.session',fromlist=['create_session_factory']).create_session_factory(f'sqlite:///{database.as_posix()}')).get_completed('workspace-a','mapping',source.id,'hash-two')==changed

def test_invalid_segments_and_sanitized_terminal_evidence(tmp_path):
 with pytest.raises(ValueError): TranscriptSegment(1,1,'bad')
 repo,sessions,_=_repository(tmp_path);repo.create_folder(SourceFolder('folder','workspace-a',r'D:\Videos','Folder'));repo.create_mapping(FolderAccountMapping('mapping','workspace-a','folder','account-a',PublishingPlatform.YOUTUBE,'channel-a','profile-a'));source=repo.get_or_create_source_file(MappingSourceFile('file','workspace-a','mapping','hash',r'D:\Videos\one.mp4'))
 store=TranscriptRepository(sessions);store.record_state('workspace-a','mapping',source.id,'hash',TranscriptState.NO_SPEECH,safe_error_code='no_audio')
 assert store.list('workspace-a','mapping',source.id)[0].safe_error_code=='no_audio'
