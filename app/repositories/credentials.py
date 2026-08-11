from uuid import uuid4
from app.database.models import CredentialRecord
class CredentialRepository:
 def __init__(self,sessions):self.sessions=sessions
 def get(self,account_id):
  with self.sessions() as s:return s.query(CredentialRecord).filter_by(social_account_id=account_id).one_or_none()
 def upsert(self,account_id,provider,blob,scopes):
  with self.sessions() as s:
   item=s.query(CredentialRecord).filter_by(social_account_id=account_id).one_or_none()
   if item:item.encrypted_credentials=blob;item.scopes=scopes
   else:item=CredentialRecord(id=str(uuid4()),social_account_id=account_id,provider=provider,encrypted_credentials=blob,scopes=scopes);s.add(item)
   s.commit()
 def delete(self,account_id):
  with self.sessions() as s:
   item=s.query(CredentialRecord).filter_by(social_account_id=account_id).one_or_none()
   if item:s.delete(item);s.commit()
