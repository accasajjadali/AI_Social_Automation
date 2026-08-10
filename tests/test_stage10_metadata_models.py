import pytest
from pydantic import ValidationError
from app.application.metadata_models import MetadataRequest,MetadataResult,MetadataOutputType,MetadataValidationError
from app.application.channel_profiles import ChannelPlatform,ContentType
def request(**changes):
 data=dict(channel_profile_id="profile",topic="topic",content_type=ContentType.VIDEO,platforms=(ChannelPlatform.YOUTUBE,),outputs=(MetadataOutputType.TITLE,)) ; data.update(changes); return MetadataRequest(**data)
def test_request_and_result_round_trip():
 assert request(counts={MetadataOutputType.TITLE:2}).counts[MetadataOutputType.TITLE]==2
 result=MetadataResult(provider_id="mock",channel_profile_id="profile",values={MetadataOutputType.TITLE:("Title",)},warnings=(" warning ",))
 assert MetadataResult.from_json(result.to_json())==result
@pytest.mark.parametrize("changes",[{"topic":"","source_text":""},{"outputs":()},{"platforms":()},{"counts":{MetadataOutputType.TITLE:0}}])
def test_invalid_requests_are_rejected(changes):
 with pytest.raises(ValidationError):request(**changes)
def test_malformed_result_fails_safely():
 with pytest.raises(MetadataValidationError):MetadataResult.from_json('{"provider_id":1}')
