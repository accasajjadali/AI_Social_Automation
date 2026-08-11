from app.application.ai_engine import AiEngine
from app.application.channel_profiles import ChannelPlatform, ChannelProfile, ContentType
from app.database.session import create_database, create_session_factory
from app.application.folder_metadata import ApprovedMetadataContext, FolderMetadataHandoffService
from app.application.metadata_models import MetadataOutputType, MetadataRequest
from app.application.metadata_service import MetadataGenerationError, MetadataGenerationService
from app.repositories.channel_profiles import ChannelProfileRepository


class _UnavailableGeneration:
    def generate(self, request):
        raise MetadataGenerationError("not for display")


def _context():
    return ApprovedMetadataContext(
        workspace_id="workspace", mapping_id="mapping", source_file_id="source", source_fingerprint="fingerprint",
        channel_profile_id="profile", transcript_id="transcript", proposal_id="proposal", rendered_output_id="output",
        topic="Local workflow", transcript_excerpt="A concise approved transcript excerpt.", hook_candidate="How local delivery works",
    )


def _request():
    return MetadataRequest(
        channel_profile_id="profile", topic="ignored", source_text="ignored", content_type=ContentType.SHORT_FORM_VIDEO,
        platforms=(ChannelPlatform.YOUTUBE, ChannelPlatform.TIKTOK), outputs=(MetadataOutputType.TITLE,),
    )


def test_handoff_generates_mapping_scoped_editable_drafts_without_persisting_prompt(tmp_path):
    url = f"sqlite:///{(tmp_path / 'metadata.sqlite3').as_posix()}"
    create_database(url)
    profiles = ChannelProfileRepository(create_session_factory(url))
    profiles.create("workspace", ChannelProfile(id="profile", name="Local channel"))
    generation = MetadataGenerationService(profiles, AiEngine.offline_default(), "workspace")

    drafts = FolderMetadataHandoffService(generation).generate(_context(), _request())

    assert [draft.platform for draft in drafts] == [ChannelPlatform.YOUTUBE, ChannelPlatform.TIKTOK]
    assert all(draft.result.values[MetadataOutputType.TITLE] for draft in drafts)
    assert all(draft.result.provider_id == "mock" for draft in drafts)
    assert not hasattr(FolderMetadataHandoffService(generation), "repository")


def test_unavailable_generation_returns_safe_editable_local_remediation():
    drafts = FolderMetadataHandoffService(_UnavailableGeneration()).generate(_context(), _request())

    assert len(drafts) == 2
    assert all(draft.result.provider_id == "offline-fallback" for draft in drafts)
    assert all(draft.result.values == {} for draft in drafts)
    assert all(draft.remediation == "Metadata generation is unavailable. Add or edit metadata locally before queueing." for draft in drafts)
