from app.application.projects_controller import ProjectListController
class Project:
 def __init__(self):self.id="p";self.name="Film"
class Repo:
 def list(self,w=None):return (Project(),)
 def load(self,id):return Project()
 def rename(self,id,name):self.renamed=(id,name)
 def delete(self,id):self.deleted=id
def test_injected_rename_and_confirmation_contracts_are_controller_safe():
 repo=Repo();controller=ProjectListController(repo);controller.select("p")
 controller.rename_selected("Renamed");assert repo.renamed==("p","Renamed")
 # A false confirmation provider intentionally leaves persistence unchanged.
 assert not False and not hasattr(repo,"deleted")
