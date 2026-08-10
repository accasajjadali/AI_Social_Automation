"""Provider-neutral, Qt-free metadata prompt and generation service."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from app.application.ai_engine import AiEngine, AiEngineError
from app.application.metadata_models import MetadataRequest, MetadataResult, MetadataValidationError
from app.application.platform_rules import output_limit

class MetadataGenerationError(RuntimeError): pass

class MetadataPromptBuilder:
 def build(self, request, profile):
  platforms=", ".join(p.value for p in request.platforms)
  outputs="\n".join(f"- {o.value}: {request.counts.get(o,1)} (limit {min(output_limit(p,o) for p in request.platforms)})" for o in request.outputs)
  return ("Return JSON object with key values mapping output names to arrays of strings.\n"
   f"Platforms: {platforms}\nContent type: {request.content_type.value}\nTopic: {request.topic}\nSource: {request.source_text}\nAudience: {profile.audience}\nRegion: {', '.join(profile.geography)}\nLanguage: {request.language_override or profile.language}\nNiche: {profile.niche}\nVoice: {profile.brand_voice}\nTone: {', '.join(request.tone_override.split(',') if request.tone_override else profile.tone)}\nRequired: {', '.join(profile.required_phrases)}\nForbidden: {', '.join(profile.forbidden_phrases)}\nCTA: {request.cta_override or profile.cta}\nHashtag maximum: {min(profile.hashtag_rules.max_count, min(output_limit(p, __import__('app.application.metadata_models',fromlist=['MetadataOutputType']).MetadataOutputType.HASHTAGS) for p in request.platforms))}\nRequested outputs:\n{outputs}\nExtra instructions: {request.extra_instructions}")

class MetadataGenerationService:
 def __init__(self, profiles, engine:AiEngine, workspace_id:str, prompt_builder=None): self.profiles,self.engine,self.workspace_id,self.prompts=profiles,engine,workspace_id,prompt_builder or MetadataPromptBuilder()
 def generate(self, request:MetadataRequest)->MetadataResult:
  profile=self.profiles.get(self.workspace_id,request.channel_profile_id)
  if profile is None: raise MetadataGenerationError("Selected channel profile is unavailable.")
  try: response=self.engine.generate("metadata",self.prompts.build(request,profile),require_json=True)
  except AiEngineError as error: raise MetadataGenerationError("Metadata provider is unavailable.") from error
  try:
   data=response.structured_data or json.loads(response.text)
   result=MetadataResult(provider_id=response.provider_id,channel_profile_id=profile.id,values={key:tuple(value) for key,value in data["values"].items()},warnings=tuple(data.get("warnings",())))
  except Exception as error: raise MetadataGenerationError("Metadata provider returned malformed structured output.") from error
  return result
