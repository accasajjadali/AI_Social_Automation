from app.application.channel_profiles import ChannelProfile
from app.application.channel_profiles_controller import ChannelProfilesController
class Service:
 def __init__(self):self.items=[];self.default=None
 def list(self):return tuple(self.items)
 def get(self,i):return next((p for p in self.items if p.id==i),None)
 def create(self,p):self.items.append(p);return p
 def update(self,p):return p
 def duplicate(self,i):p=self.get(i); return self.create(p.model_copy(update={"id":"copy","name":"Copy"}))
 def delete(self,i):self.items[:]=[p for p in self.items if p.id!=i];return True
 def set_default(self,i):self.default=self.get(i);return self.default
 def get_default(self):return self.default
def test_controller_profile_lifecycle():
 s=Service();c=ChannelProfilesController(s); p=c.save(ChannelProfile(id="one",name="One")); assert c.refresh().profiles==(p,); assert c.duplicate("one").name=="Copy"; c.set_default("one"); assert s.default.id=="one"; assert c.delete("one")
