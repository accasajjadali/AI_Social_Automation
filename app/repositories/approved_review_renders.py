"""Scoped persistence for approved-review render plans and results."""
from datetime import datetime, timezone
import json
from sqlalchemy import select
from app.database.models import ApprovedReviewRenderRecord

class ApprovedReviewRenderRepository:
 def __init__(self,sessions): self.sessions=sessions
 def _query(self,w,m,s): return select(ApprovedReviewRenderRecord).where(ApprovedReviewRenderRecord.workspace_id==w,ApprovedReviewRenderRecord.mapping_id==m,ApprovedReviewRenderRecord.source_file_id==s)
 def get(self,w,m,s,identifier):
  with self.sessions() as session:return session.scalar(self._query(w,m,s).where(ApprovedReviewRenderRecord.id==identifier))
 def latest(self,w,m,s):
  with self.sessions() as session:return session.scalar(self._query(w,m,s).order_by(ApprovedReviewRenderRecord.updated_at.desc()))
 def begin(self,plan,path,review_updated_at):
  now=datetime.now(timezone.utc)
  with self.sessions.begin() as session:
   row=session.get(ApprovedReviewRenderRecord,plan.id)
   if row is None:
    row=ApprovedReviewRenderRecord(id=plan.id,workspace_id=plan.workspace_id,mapping_id=plan.mapping_id,source_file_id=plan.source_file_id,source_fingerprint=plan.source_fingerprint,review_updated_at=review_updated_at,plan_json=json.dumps(plan.mapping(),sort_keys=True,separators=(',',':')),output_path=str(path),status='pending',progress=0,created_at=now,updated_at=now);session.add(row)
   elif (row.workspace_id,row.mapping_id,row.source_file_id)!=(plan.workspace_id,plan.mapping_id,plan.source_file_id):raise ValueError('Render identity is unavailable.')
   else: row.status='pending';row.progress=0;row.safe_error_code=None;row.updated_at=now
   session.flush();return row
 def progress(self,identifier,value):
  with self.sessions.begin() as session: row=session.get(ApprovedReviewRenderRecord,identifier);row.status='running';row.progress=max(row.progress,min(99,value));row.updated_at=datetime.now(timezone.utc)
 def complete(self,identifier,digest):
  with self.sessions.begin() as session: row=session.get(ApprovedReviewRenderRecord,identifier);row.status='completed';row.progress=100;row.output_hash=digest;row.safe_error_code=None;row.updated_at=datetime.now(timezone.utc);session.flush();return row
 def fail(self,identifier,code):
  with self.sessions.begin() as session: row=session.get(ApprovedReviewRenderRecord,identifier);row.status='failed';row.safe_error_code=code;row.updated_at=datetime.now(timezone.utc)
