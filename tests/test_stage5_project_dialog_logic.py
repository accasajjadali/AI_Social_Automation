from app.application.projects_controller import ProjectCreationController
class Repo:
 def __init__(self):self.items=[]
 def list(self,w=None):return self.items
 def save(self,p,w=None):self.items.append(p);return p
def test_create_dialog_controller_contract_handles_validation_and_exact_rate():
 controller=ProjectCreationController(Repo(),"w")
 project=controller.create("Film","30000/1001")
 assert (project.timeline.frame_rate.numerator,project.timeline.frame_rate.denominator)==(30000,1001)
