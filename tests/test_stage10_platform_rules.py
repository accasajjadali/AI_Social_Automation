from app.application.channel_profiles import ChannelPlatform
from app.application.metadata_models import MetadataOutputType
from app.application.platform_rules import output_limit,platform_rules
def test_all_supported_platforms_have_deterministic_rules():
 for platform in ChannelPlatform:
  assert platform_rules(platform).title_max>0
  assert output_limit(platform,MetadataOutputType.TITLE)==platform_rules(platform).title_max
