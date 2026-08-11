"""Offline S7.5 YouTube adapter tests with deterministic fake transport only."""
from datetime import UTC, datetime

import pytest

from app.domain.publishing import Caption, Hashtags, PostDraft, PublicationAttempt, PublishingAccountReference, PublishingPlatform, SelectedMediaReference, SelectedPlatforms
from app.platforms.youtube_adapter import (
    YouTubeAdapterError, YouTubeCompletion, YouTubeProgress, YouTubePublishConfiguration,
    YouTubePublishingAdapter, sanitize_youtube_error,
)
from app.platforms.publishing_adapters import PublicationSubmissionRequest
from app.security.publishing_credentials import CredentialMaterial, CredentialReference, FakeCredentialProvider


class Session:
    def __init__(self, events): self.events=list(events); self.cancelled=False
    def next_chunk(self):
        if not self.events: raise RuntimeError("unexpected end")
        event=self.events.pop(0)
        if isinstance(event, Exception): raise event
        return event
    def cancel(self):
        if self.cancelled: return False
        self.cancelled=True; return True


class Transport:
    def __init__(self, channel="channel", events=()): self.channel=channel; self.events=events; self.requests=[]; self.credentials=[]
    def channel_id(self, credential): self.credentials.append(credential); return self.channel
    def begin_resumable(self, request, credential): self.requests.append(request); self.credentials.append(credential); self.session=Session(self.events); return self.session


def request(tmp_path, attempt_id="attempt-1"):
    path=tmp_path / "video.mp4"; path.write_bytes(b"video")
    account=PublishingAccountReference("account", PublishingPlatform.YOUTUBE)
    draft=PostDraft(SelectedMediaReference("media", path), Caption("description"), Hashtags(), SelectedPlatforms((PublishingPlatform.YOUTUBE,)))
    return PublicationSubmissionRequest(PublicationAttempt(attempt_id, "publication", PublishingPlatform.YOUTUBE, 1, datetime(2026,1,1,tzinfo=UTC)), account, draft)


def adapter(provider, transport=None, *, enabled=True):
    return YouTubePublishingAdapter(credentials=provider, credential_reference=lambda account: CredentialReference("credential", account), configuration=lambda _request: YouTubePublishConfiguration("channel", "Title", "Description", "private"), transport=transport, enabled=enabled, now=lambda:datetime(2026,1,1,tzinfo=UTC))


def test_disabled_adapter_is_safe_and_never_calls_a_transport(tmp_path):
    transport=Transport(); value=adapter(FakeCredentialProvider(), transport, enabled=False)
    result=value.validate_account(request(tmp_path).account)
    assert not result.is_valid and result.error_code == "youtube_unavailable" and not transport.requests


def test_resumable_success_verifies_channel_builds_private_request_and_persists_safe_result(tmp_path):
    provider=FakeCredentialProvider(); req=request(tmp_path); provider.store(CredentialReference("credential", req.account), CredentialMaterial("test-only-secret"))
    transport=Transport(events=(YouTubeProgress(25), YouTubeProgress(100), YouTubeCompletion("video_123", "private")))
    value=adapter(provider, transport)
    receipt=value.submit_from_reference(req, CredentialReference("credential", req.account))
    result=value.query_result(receipt)
    assert transport.requests[0].privacy == "private" and transport.requests[0].idempotency_key == "attempt-1"
    assert result.external_publication_id == "video_123" and "test-only-secret" not in repr(result)


def test_channel_mismatch_missing_credentials_and_invalid_media_fail_safely_without_upload(tmp_path):
    req=request(tmp_path); transport=Transport(channel="different", events=(YouTubeCompletion("video", "private"),)); provider=FakeCredentialProvider()
    with pytest.raises(YouTubeAdapterError) as missing: adapter(provider, transport).submit_from_reference(req, CredentialReference("credential", req.account))
    assert missing.value.code == "credential_missing" and not transport.requests
    provider.store(CredentialReference("credential", req.account), CredentialMaterial("test-only-secret"))
    with pytest.raises(YouTubeAdapterError) as mismatch: adapter(provider, transport).submit_from_reference(req, CredentialReference("credential", req.account))
    assert mismatch.value.code == "channel_mismatch" and not transport.requests
    req.draft.media.local_path.unlink()
    assert adapter(provider, transport).validate_submission(req).error_code == "media_unavailable"


def test_duplicate_submission_is_idempotent_and_cancel_is_idempotent(tmp_path):
    provider=FakeCredentialProvider(); req=request(tmp_path); ref=CredentialReference("credential", req.account); provider.store(ref, CredentialMaterial("test-only-secret"))
    transport=Transport(events=(YouTubeCompletion("video", "private"),)); value=adapter(provider, transport)
    first=value.submit_from_reference(req, ref); second=value.submit_from_reference(req, ref)
    assert first == second and len(transport.requests) == 1
    assert value.cancel(first) and not value.cancel(first)


@pytest.mark.parametrize("error,code,retryable", [(type("E",(Exception,),{"status":503})("Bearer abc.token"), "youtube_temporary", True), (type("E",(Exception,),{"status":400})("token=secret rejected"), "youtube_rejected", False)])
def test_transport_errors_are_classified_and_redacted(error, code, retryable):
    actual_code, message, actual_retryable=sanitize_youtube_error(error)
    assert actual_code == code and actual_retryable is retryable
    assert "abc.token" not in message and "secret" not in message


def test_malformed_completion_and_transient_upload_error_are_safe(tmp_path):
    provider=FakeCredentialProvider(); req=request(tmp_path); ref=CredentialReference("credential", req.account); provider.store(ref, CredentialMaterial("test-only-secret"))
    malformed=adapter(provider, Transport(events=(object(),)))
    with pytest.raises(YouTubeAdapterError, match="invalid upload response") as error: malformed.submit_from_reference(req, ref)
    assert error.value.code == "youtube_response_invalid"
    transient=adapter(provider, Transport(events=(type("E",(Exception,),{"status":503})("authorization=secret"),)))
    with pytest.raises(YouTubeAdapterError) as error: transient.submit_from_reference(req, ref)
    assert error.value.code == "youtube_temporary" and error.value.retryable and "secret" not in str(error.value)


def test_orchestrator_passes_only_a_reference_to_the_youtube_adapter(tmp_path):
    from app.application.publishing_orchestrator import PublishingOrchestrator
    req=request(tmp_path); ref=CredentialReference("credential", req.account); provider=FakeCredentialProvider(); provider.store(ref, CredentialMaterial("test-only-secret"))
    value=adapter(provider, Transport(events=(YouTubeCompletion("video", "private"),)))
    entry=type("Entry", (), {"status":"queued", "available_at":None, "attempt_generation":0, "scheduled_publication_id":"publication", "safe_error_code":None})()
    class Queue:
        def transition(self, item, target, **kwargs):
            if kwargs.get("generation") is not None and kwargs["generation"] != item.attempt_generation: return item
            if target == "processing": item.attempt_generation += 1
            item.status=target; item.safe_error_code=kwargs.get("error_code"); item.external_publication_id=kwargs.get("external_publication_id"); return item
    class UnexpectedCredentials:
        def retrieve(self, _reference): raise AssertionError("orchestrator must not resolve YouTube credentials")
    orchestration=PublishingOrchestrator(Queue(), resolve_work=lambda _: (req.account, ref, req.draft), credentials=UnexpectedCredentials(), adapters={PublishingPlatform.YOUTUBE:value}, now=lambda:datetime(2026,1,1,tzinfo=UTC), attempt_id=lambda _entry:"attempt-1")
    result=orchestration.dispatch(entry)
    assert result.status == "published" and result.external_publication_id == "video"


def test_youtube_pilot_documentation_requires_explicit_external_approval():
    text=open("docs/youtube-pilot.md", encoding="utf-8").read().casefold()
    assert "no bundled http client" in text and "google cloud project" in text and "private-video" in text
