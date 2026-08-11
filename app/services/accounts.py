from datetime import datetime,timezone
from app.services.permissions import require_workspace
PLATFORMS={"youtube","facebook","instagram","tiktok","linkedin","threads","x","pinterest","bluesky"}
STATUSES={"configured","connected","disconnected","invalid","disabled"}
class AccountService:
 def __init__(self,repo,workspaces,audit):self.repo,self.workspaces,self.audit=repo,workspaces,audit
 def create(self,user,workspace,platform,name,identifier,username=None,notes=None):
  require_workspace(self.workspaces,user,workspace,"manager")
  if platform not in PLATFORMS:raise ValueError("Unsupported platform")
  if self.repo.exists_duplicate(workspace.id,platform,identifier):raise ValueError("Duplicate account in workspace")
  item=self.repo.create(workspace.id,platform,name,identifier,username,notes);self.audit.record("account.created",item.id,{},user_id=user.id,workspace_id=workspace.id);return item
 def list(self,user,workspace,platform=None,status=None):require_workspace(self.workspaces,user,workspace,"viewer");return self.repo.list(workspace.id,platform,status)
 def get(self,user,workspace,id):require_workspace(self.workspaces,user,workspace,"viewer");return self.repo.get(workspace.id,id)
 def change(self,user,workspace,id,**values):
  require_workspace(self.workspaces,user,workspace,"manager")
  if values.get("platform") and values["platform"] not in PLATFORMS:raise ValueError("Unsupported platform")
  item=self.repo.get(workspace.id,id)
  if not item:raise ValueError("Account not found")
  if self.repo.exists_duplicate(workspace.id,values.get("platform",item.platform),values.get("account_identifier",item.account_identifier),id):raise ValueError("Duplicate account in workspace")
  return self.repo.update(workspace.id,id,**values)
 def enable(self,user,workspace,id):require_workspace(self.workspaces,user,workspace,"manager");return self.repo.enable(workspace.id,id)
 def disable(self,user,workspace,id):require_workspace(self.workspaces,user,workspace,"manager");return self.repo.disable(workspace.id,id)
 def remove(self,user,workspace,id):require_workspace(self.workspaces,user,workspace,"manager");self.repo.delete(workspace.id,id)
 def validate_local(self,workspace_id,id):
  item=self.repo.get(workspace_id,id)
  if not item:raise ValueError("Account ownership mismatch")
  return self.repo.update(workspace_id,id,status="configured" if item.is_active else "disabled",last_validation_at=datetime.now(timezone.utc))
