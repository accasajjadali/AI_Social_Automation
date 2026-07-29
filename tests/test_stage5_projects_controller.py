import pytest
from app.application.projects_controller import ProjectListController, ProjectCreationController
from app.domain.editing import FrameRate
class Repo:
 def list(self,workspace=None):return ("one","two")
 def recent(self,limit,workspace=None):return ("two",)[:limit]
def test_project_list_controller_refreshes_selects_and_lists_recent():
 controller=ProjectListController(Repo(),"w");assert controller.refresh().projects==("one","two");controller.select("two");assert controller.refresh().selected_id=="two" and controller.recent()==("two",)
class CreatingRepo:
 def __init__(self):self.items=[]
 def list(self,workspace=None):return self.items
 def save(self,project,workspace=None):self.items.append(project);return project
def test_project_creation_validates_name_and_preserves_exact_rate():
 repo=CreatingRepo();created=ProjectCreationController(repo,"w").create("Film","30000/1001")
 assert created.timeline.frame_rate==FrameRate(30000,1001)
 with pytest.raises(ValueError):ProjectCreationController(repo,"w").create("film",24)
def test_project_actions_delegate_to_repository_and_clear_deleted_selection():
 class ActionRepo(Repo):
  def load(self,id):return "project" if id=="one" else None
  def rename(self,id,name):self.renamed=(id,name)
  def duplicate(self,id,name=None):return type("Copy",(),{"id":"copy"})()
  def delete(self,id):self.deleted=id
 repo=ActionRepo();controller=ProjectListController(repo);controller.select("one")
 assert controller.open_selected()=="project";controller.rename_selected("New");assert repo.renamed==("one","New")
 assert controller.duplicate_selected().id=="copy" and controller.selected_id=="copy";controller.delete_selected();assert repo.deleted=="copy" and controller.selected_id is None
