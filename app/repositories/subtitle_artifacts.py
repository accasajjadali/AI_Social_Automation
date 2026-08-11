from sqlalchemy import select
from app.database.models import SubtitleArtifactRecord
class SubtitleArtifactRepository:
 def __init__(self,sessions):self.sessions=sessions
 def get_or_create(self,**values):
  with self.sessions.begin() as s:
   row=s.scalar(select(SubtitleArtifactRecord).where(SubtitleArtifactRecord.workspace_id==values['workspace_id'],SubtitleArtifactRecord.mapping_id==values['mapping_id'],SubtitleArtifactRecord.source_file_id==values['source_file_id'],SubtitleArtifactRecord.source_fingerprint==values['source_fingerprint'],SubtitleArtifactRecord.mode==values['mode'],SubtitleArtifactRecord.format==values['format'],SubtitleArtifactRecord.policy_version==values['policy_version'],SubtitleArtifactRecord.state=='completed'))
   if row:return row,False
   for stale in s.scalars(select(SubtitleArtifactRecord).where(SubtitleArtifactRecord.workspace_id==values['workspace_id'],SubtitleArtifactRecord.mapping_id==values['mapping_id'],SubtitleArtifactRecord.source_file_id==values['source_file_id'],SubtitleArtifactRecord.state.in_(['pending','running','completed']))).all():stale.state='stale'
   row=SubtitleArtifactRecord(id=__import__('uuid').uuid4().hex,state='pending',warnings_json='[]',**values);s.add(row);s.flush();return row,True
 def transition(self,identifier,state,artifact_path=None,content_hash=None,safe_error_code=None):
  with self.sessions.begin() as s:
   row=s.get(SubtitleArtifactRecord,identifier)
   if row is None:raise KeyError(identifier)
   row.state=state;row.artifact_path=artifact_path or row.artifact_path;row.content_hash=content_hash or row.content_hash;row.safe_error_code=safe_error_code;return row
 def recover(self):
  with self.sessions.begin() as s:
   for row in s.scalars(select(SubtitleArtifactRecord).where(SubtitleArtifactRecord.state.in_(['pending','running']))).all():row.state='interrupted';row.safe_error_code='interrupted'
