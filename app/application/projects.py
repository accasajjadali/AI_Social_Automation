"""Exact, explicit persistence for local editing projects."""
from dataclasses import dataclass
from uuid import uuid4
from app.domain.editing import Clip, FrameRate, MediaReference, Timeline, Track, TrackType

@dataclass(frozen=True)
class StoredClip:
    id:str; media_asset_id:str; timeline_start_numerator:int; timeline_start_denominator:int; source_in_numerator:int; source_in_denominator:int; source_out_numerator:int; source_out_denominator:int; position:int
@dataclass(frozen=True)
class StoredTrack:
    id:str; name:str; track_type:str; position:int; clips:tuple[StoredClip,...]=()
@dataclass(frozen=True)
class StoredProject:
    id:str; name:str; frame_rate_numerator:int; frame_rate_denominator:int; duration_numerator:int; duration_denominator:int; tracks:tuple[StoredTrack,...]=()

class ProjectStore:
    """Small repository protocol; adapters may persist this explicit schema in SQLite."""
    def __init__(self): self._items={}
    def save(self, project:StoredProject)->StoredProject: self._items[project.id]=project; return project
    def get(self, project_id:str)->StoredProject|None: return self._items.get(project_id)
    def list(self)->tuple[StoredProject,...]: return tuple(self._items.values())
    def delete(self, project_id:str)->None: self._items.pop(project_id,None)

class ProjectApplicationService:
    def __init__(self, store:ProjectStore): self.store=store
    def create(self,name:str,frame_rate:FrameRate|int=24)->StoredProject:
        rate=FrameRate.from_value(frame_rate)
        if not isinstance(name,str) or not name.strip(): raise ValueError("project name is required")
        return self.store.save(StoredProject(str(uuid4()),name.strip(),rate.numerator,rate.denominator,0,1))
