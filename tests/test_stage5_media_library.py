from app.application.media_library import MediaLibraryController
class Asset:
 def __init__(self,id,filename,media_type="video"):self.id=id;self.filename=filename;self.media_type=media_type
class Repository:
 def search(self,*args,**kwargs):return [Asset("b","z.mp4"),Asset("a","a.mp4")]
 def get_by_id(self,w,id):return Asset(id,"a.mp4")
def test_media_library_controller_sorts_selects_and_loads_details():
 controller=MediaLibraryController(Repository(),"workspace"); state=controller.refresh(); assert [a.id for a in state.assets]==["a","b"]
 controller.select("a"); assert controller.details().id=="a"

def test_media_library_controller_forwards_search_and_type_filter():
 class FilteringRepository(Repository):
  def search(self,workspace_id,**kwargs): self.kwargs=kwargs; return []
 repository=FilteringRepository(); MediaLibraryController(repository,"w").refresh(search="bird",media_type="video")
 assert repository.kwargs=={"text":"bird","media_type":"video"}
