"""Secret-free, mapping-scoped transcript persistence."""
import json
from sqlalchemy import select
from app.application.transcripts import Transcript, TranscriptSegment, TranscriptState
from app.database.models import FolderSourceFileRecord, TranscriptRecord

class TranscriptRepository:
 def __init__(self,sessions): self.sessions=sessions
 def _decode(self,row):
  try:
   segments=tuple(TranscriptSegment(**item) for item in json.loads(row.segments_json))
   return Transcript(row.source_fingerprint,row.language,row.text,segments,row.provider_id)
  except Exception as error: raise ValueError('Stored transcript is invalid.') from error
 def get_completed(self,w,mapping,source,fingerprint):
  with self.sessions() as s:
   row=s.scalar(select(TranscriptRecord).where(TranscriptRecord.workspace_id==w,TranscriptRecord.mapping_id==mapping,TranscriptRecord.source_file_id==source,TranscriptRecord.source_fingerprint==fingerprint,TranscriptRecord.state==TranscriptState.COMPLETED.value))
   return None if row is None else self._decode(row)
 def save_completed(self,w,mapping,source,run,transcript):
  with self.sessions.begin() as s:
   file=s.scalar(select(FolderSourceFileRecord).where(FolderSourceFileRecord.workspace_id==w,FolderSourceFileRecord.id==source,FolderSourceFileRecord.mapping_id==mapping))
   if file is None: raise ValueError('Transcript source is unavailable.')
   existing=s.scalar(select(TranscriptRecord).where(TranscriptRecord.workspace_id==w,TranscriptRecord.mapping_id==mapping,TranscriptRecord.source_file_id==source,TranscriptRecord.source_fingerprint==transcript.source_fingerprint,TranscriptRecord.state==TranscriptState.COMPLETED.value))
   if existing:return self._decode(existing)
   for stale in s.scalars(select(TranscriptRecord).where(TranscriptRecord.workspace_id==w,TranscriptRecord.mapping_id==mapping,TranscriptRecord.source_file_id==source,TranscriptRecord.state==TranscriptState.COMPLETED.value)).all(): stale.state=TranscriptState.STALE.value
   row=TranscriptRecord(id=__import__('uuid').uuid4().hex,workspace_id=w,mapping_id=mapping,source_file_id=source,run_id=run,source_fingerprint=transcript.source_fingerprint,state='completed',provider_id=transcript.provider_id,language=transcript.language,text=transcript.text,segments_json=json.dumps([segment.__dict__ for segment in transcript.segments],sort_keys=True,separators=(',',':')))
   s.add(row); return transcript
 def record_state(self,w,mapping,source,fingerprint,state,provider_id='unavailable',language='und',safe_error_code=None):
  state=TranscriptState(state)
  if state is TranscriptState.COMPLETED: raise ValueError('Completed transcripts require transcript content.')
  with self.sessions.begin() as s:
   s.add(TranscriptRecord(id=__import__('uuid').uuid4().hex,workspace_id=w,mapping_id=mapping,source_file_id=source,source_fingerprint=fingerprint,state=state.value,provider_id=provider_id,language=language,text='',segments_json='[]',safe_error_code=safe_error_code))
 def list(self,w,mapping,source):
  with self.sessions() as s:return tuple(s.scalars(select(TranscriptRecord).where(TranscriptRecord.workspace_id==w,TranscriptRecord.mapping_id==mapping,TranscriptRecord.source_file_id==source).order_by(TranscriptRecord.created_at)).all())
