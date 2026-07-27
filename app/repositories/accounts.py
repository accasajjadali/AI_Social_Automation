from uuid import uuid4
from app.database.models import SocialAccount
class AccountRepository:
 def __init__(self,sessions):self.sessions=sessions
 def create(self,workspace_id,platform,display_name,identifier,username=None,notes=None):
  with self.sessions() as s:item=SocialAccount(id=str(uuid4()),workspace_id=workspace_id,platform=platform,account_name=display_name,display_name=display_name,account_identifier=identifier,username=username,notes=notes,status="configured",connection_status="configured");s.add(item);s.commit();s.refresh(item);return item
 def get(self,workspace_id,id):
  with self.sessions() as s:return s.query(SocialAccount).filter_by(workspace_id=workspace_id,id=id).one_or_none()
 def list(self,workspace_id=None,platform=None,status=None):
  with self.sessions() as s:
   q=s.query(SocialAccount)
   for key,value in (("workspace_id",workspace_id),("platform",platform),("status",status)):
    if value:q=q.filter_by(**{key:value})
   return q.all()
 def list_by_workspace(self,id):return self.list(workspace_id=id)
 def list_by_platform(self,id,platform):return self.list(workspace_id=id,platform=platform)
 def exists_duplicate(self,workspace_id,platform,identifier,exclude_id=None):
  with self.sessions() as s:
   q=s.query(SocialAccount).filter_by(workspace_id=workspace_id,platform=platform,account_identifier=identifier)
   if exclude_id:q=q.filter(SocialAccount.id!=exclude_id)
   return q.first() is not None
 def update(self,workspace_id,id,**values):
  with self.sessions() as s:
   item=s.query(SocialAccount).filter_by(workspace_id=workspace_id,id=id).one_or_none()
   if not item:raise ValueError("Account not found")
   if values.get("display_name") is not None:values["account_name"]=values["display_name"]
   if values.get("status") is not None:values["connection_status"]=values["status"]
   if values.get("connection_status") is not None:values["status"]=values["connection_status"]
   for key,value in values.items():
    if value is not None:setattr(item,key,value)
   s.commit();s.refresh(item);return item
 def enable(self,w,id):return self.update(w,id,is_active=True,status="configured")
 def disable(self,w,id):return self.update(w,id,is_active=False,status="disabled")
 def delete(self,w,id):
  with self.sessions() as s:
   item=s.query(SocialAccount).filter_by(workspace_id=w,id=id).one_or_none()
   if item:s.delete(item);s.commit()
