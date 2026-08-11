from uuid import uuid4
from app.database.models import SocialAccount
STATUSES={"configured","connected","disconnected","invalid","disabled"}
class SocialAccountRepository:
    def __init__(self,sessions):self.sessions=sessions
    def add(self,workspace_id,project_id,platform,account_name):
        if platform not in {"youtube","facebook","instagram","tiktok","linkedin","threads","x","pinterest","bluesky"}:raise ValueError("Unsupported platform")
        with self.sessions() as s:item=SocialAccount(id=str(uuid4()),workspace_id=workspace_id,platform=platform,account_name=account_name,display_name=account_name,account_identifier=account_name,status="configured",connection_status="configured");s.add(item);s.commit();return item
    def list(self,workspace_id):
        with self.sessions() as s:return s.query(SocialAccount).filter_by(workspace_id=workspace_id).all()
    def get(self,workspace_id,id):
        with self.sessions() as s:return s.query(SocialAccount).filter_by(workspace_id=workspace_id,id=id).one_or_none()
    def remove(self,workspace_id,id):
        with self.sessions() as s:
            item=s.query(SocialAccount).filter_by(workspace_id=workspace_id,id=id).one_or_none()
            if item:s.delete(item);s.commit()
