from app.application.metadata_service import MetadataPromptBuilder
from app.application.metadata_models import MetadataRequest,MetadataOutputType
from app.application.channel_profiles import ChannelProfile,ChannelPlatform,ContentType
def test_prompt_contains_profile_request_and_rules():
 r=MetadataRequest(channel_profile_id="p",topic="Topic",content_type=ContentType.VIDEO,platforms=(ChannelPlatform.YOUTUBE,),outputs=(MetadataOutputType.TITLE,))
 p=ChannelProfile(id="p",name="P",audience="Creators",niche="Education",brand_voice="Clear",required_phrases=("must",),forbidden_phrases=("never",))
 text=MetadataPromptBuilder().build(r,p)
 assert "Topic" in text and "Creators" in text and "limit 100" in text and "must" in text
