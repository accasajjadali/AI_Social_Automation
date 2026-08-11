from app.application.composition import compose_application
from app.application.projects import ProjectApplicationService, ProjectStore
from app.domain.editing import FrameRate
def test_composition_owns_shared_project_service():
 container=compose_application(); assert container.projects.store is container.project_store
def test_project_creation_preserves_exact_frame_rate():
 service=ProjectApplicationService(ProjectStore()); project=service.create("Film",FrameRate(30000,1001))
 assert (project.frame_rate_numerator,project.frame_rate_denominator)==(30000,1001)
def test_composition_shares_injected_project_repository_between_controllers():
 class Repository:
  def list(self,*args):return ()
 repository=Repository();container=compose_application(project_repository=repository,workspace_id="w")
 assert container.project_list.repository is repository and container.project_creation.repository is repository
