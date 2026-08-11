"""Qt-free repository-backed Media Library presentation controller."""
from dataclasses import dataclass
@dataclass(frozen=True)
class MediaLibraryState:
    assets: tuple; selected_id: str|None=None
class MediaLibraryController:
    def __init__(self, repository, workspace_id:str): self.repository=repository; self.workspace_id=workspace_id; self.selected_id=None
    def refresh(self, *, search:str="", media_type:str|None=None, sort_by:str="filename"):
        items=list(self.repository.search(self.workspace_id,text=search or None,media_type=media_type))
        items.sort(key=lambda item:getattr(item,sort_by,"") or "")
        return MediaLibraryState(tuple(items),self.selected_id)
    def select(self, asset_id:str|None): self.selected_id=asset_id
    def details(self): return self.repository.get_by_id(self.workspace_id,self.selected_id) if self.selected_id else None
