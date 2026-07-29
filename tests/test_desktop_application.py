from app.application.services import DesktopApplicationService
class Assets:
 def list_for_workspace(self,*args,**kwargs): return ("asset",)
 def count_for_workspace(self,*args,**kwargs): return 1
 def search(self,*args,**kwargs): return ("asset",)
def test_application_service_dashboard_and_library_are_truthful():
 service=DesktopApplicationService(Assets(),workspace_id="workspace")
 assert service.dashboard().media_count==1 and service.media_library()==("asset",)
def test_application_service_returns_empty_states_without_dependencies():
 service=DesktopApplicationService()
 assert service.dashboard().media_count==0 and service.media_library()==()
