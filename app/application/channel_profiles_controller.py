from dataclasses import dataclass
from app.application.channel_profiles import ChannelProfile,ChannelPlatform
@dataclass(frozen=True)
class ChannelProfilesState: profiles:tuple[ChannelProfile,...]; message:str=""
class ChannelProfilesController:
 def __init__(self,service): self.service=service
 def refresh(self): return ChannelProfilesState(self.service.list())
 def save(self,profile): return self.service.update(profile) if self.service.get(profile.id) else self.service.create(profile)
 def duplicate(self,profile_id): return self.service.duplicate(profile_id)
 def delete(self,profile_id): return self.service.delete(profile_id)
 def set_default(self,profile_id): return self.service.set_default(profile_id)
