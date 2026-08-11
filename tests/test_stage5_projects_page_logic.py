from app.application.projects_controller import ProjectListController
class Project:
 def __init__(self,id,name):self.id=id;self.name=name;self.frame_rate_numerator=24;self.frame_rate_denominator=1
class Repo:
 def list(self,w=None):return (Project("p","Film"),)
 def recent(self,*args):return ()
def test_projects_page_controller_state_is_repository_backed():
 state=ProjectListController(Repo()).refresh();assert state.projects[0].name=="Film"
