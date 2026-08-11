"""Durable, sanitized render-attempt state; no command paths or raw output."""
from sqlalchemy import select
from app.database.models import RenderAttemptRecord
class RenderAttemptRepository:
 def __init__(self,sessions):self.sessions=sessions
 def start(self,w,mapping,source,edit_plan,fingerprint,run_id=None,proposal_id=None,tool_version=None):
  with self.sessions.begin() as s:
   active=s.scalar(select(RenderAttemptRecord).where(RenderAttemptRecord.workspace_id==w,RenderAttemptRecord.mapping_id==mapping,RenderAttemptRecord.source_file_id==source,RenderAttemptRecord.edit_plan_id==edit_plan,RenderAttemptRecord.state.in_(['pending','running'])))
   if active:return active,False
   count=s.scalar(select(RenderAttemptRecord).where(RenderAttemptRecord.workspace_id==w,RenderAttemptRecord.mapping_id==mapping,RenderAttemptRecord.source_file_id==source,RenderAttemptRecord.edit_plan_id==edit_plan).order_by(RenderAttemptRecord.attempt_number.desc()))
   row=RenderAttemptRecord(id=__import__('uuid').uuid4().hex,workspace_id=w,mapping_id=mapping,source_file_id=source,run_id=run_id,proposal_id=proposal_id,edit_plan_id=edit_plan,source_fingerprint=fingerprint,attempt_number=(count.attempt_number+1 if count else 1),state='pending',tool_version=tool_version);s.add(row);s.flush();return row,True
 def transition(self,attempt_id,state,progress=None,safe_error_code=None,final_path=None,output_hash=None,probe_json=None):
  if state not in {'running','completed','failed','timed_out','cancelled','interrupted','stale','invalid_output'}:raise ValueError('Invalid render state.')
  with self.sessions.begin() as s:
   row=s.get(RenderAttemptRecord,attempt_id)
   if row is None:raise KeyError(attempt_id)
   row.state=state;row.progress=100 if state=='completed' else (row.progress if progress is None else max(row.progress,min(99,progress)));row.safe_error_code=safe_error_code;row.final_path=final_path or row.final_path;row.output_hash=output_hash or row.output_hash;row.probe_json=probe_json or row.probe_json;return row
 def recover(self):
  with self.sessions.begin() as s:
   for row in s.scalars(select(RenderAttemptRecord).where(RenderAttemptRecord.state.in_(['pending','running']))).all():row.state='interrupted';row.safe_error_code='interrupted'
