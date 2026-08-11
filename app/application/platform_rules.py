"""Deterministic local metadata guidance for supported publishing platforms."""
from __future__ import annotations
from dataclasses import dataclass
from app.application.channel_profiles import ChannelPlatform
from app.application.metadata_models import MetadataOutputType
@dataclass(frozen=True)
class PlatformMetadataRules:
    title_max:int; description_max:int; caption_max:int; hashtags_max:int; keywords_max:int; cta_max:int; thumbnail_text_max:int
_RULES={
 ChannelPlatform.YOUTUBE:PlatformMetadataRules(100,5000,5000,15,500,500,60),
 ChannelPlatform.YOUTUBE_SHORTS:PlatformMetadataRules(100,5000,5000,3,500,500,60),
 ChannelPlatform.FACEBOOK:PlatformMetadataRules(255,63206,63206,5,50,50,60),
 ChannelPlatform.INSTAGRAM:PlatformMetadataRules(125,2200,2200,30,30,30,60),
 ChannelPlatform.TIKTOK:PlatformMetadataRules(150,2200,2200,5,20,20,60),
 ChannelPlatform.LINKEDIN:PlatformMetadataRules(200,3000,3000,5,30,30,60),
 ChannelPlatform.X_TWITTER:PlatformMetadataRules(280,280,280,3,20,20,60),
 ChannelPlatform.GENERIC:PlatformMetadataRules(100,2000,2000,5,30,30,60),}
def platform_rules(platform:ChannelPlatform)->PlatformMetadataRules:return _RULES[platform]
def output_limit(platform:ChannelPlatform, output:MetadataOutputType)->int:
 r=platform_rules(platform); return {MetadataOutputType.TITLE:r.title_max,MetadataOutputType.DESCRIPTION:r.description_max,MetadataOutputType.CAPTION:r.caption_max,MetadataOutputType.HASHTAGS:r.hashtags_max,MetadataOutputType.KEYWORDS:r.keywords_max,MetadataOutputType.SEARCH_TAGS:r.keywords_max,MetadataOutputType.THUMBNAIL_TEXT:r.thumbnail_text_max}.get(output, r.caption_max)
