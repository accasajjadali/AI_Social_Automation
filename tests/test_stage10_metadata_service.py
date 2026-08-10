import pytest
from app.application.metadata_service import MetadataGenerationService,MetadataGenerationError
from app.application.metadata_models import MetadataRequest,MetadataOutputType
from app.application.channel_profiles import ChannelProfile,ChannelPlatform,ContentType
from app.application.ai_engine import AiResponse
class Profiles:
 def get(self,w,i): return ChannelProfile(id=i,name="P")
class Engine:
 def generate(self,*a,**k): return AiResponse("mock",'{"values":{"title":["Hello"]}}')
def test_generation_uses_injected_engine_and_returns_typed_result():
 r=MetadataRequest(channel_profile_id="p",topic="x",content_type=ContentType.VIDEO,platforms=(ChannelPlatform.YOUTUBE,),outputs=(MetadataOutputType.TITLE,))
 assert MetadataGenerationService(Profiles(),Engine(),"w").generate(r).values[MetadataOutputType.TITLE]==("Hello",)
