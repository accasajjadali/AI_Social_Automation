from datetime import UTC, datetime

import pytest

from app.domain.publishing import (
    Caption,
    Hashtags,
    PostDraft,
    PublicationAttempt,
    PublicationResult,
    PublicationStatus,
    PublishingAccountReference,
    PublishingPlatform,
    SelectedMediaReference,
    SelectedPlatforms,
)
from app.platforms.publishing_adapters import (
    AdapterValidationResult,
    FakePublishingPlatformAdapter,
    PublicationSubmissionReceipt,
    PublicationSubmissionRequest,
    PublishingAdapterError,
    PublishingAdapterOperation,
    PublishingPlatformAdapter,
)
from app.security.publishing_credentials import CredentialMaterial


def _request(platform: PublishingPlatform = PublishingPlatform.YOUTUBE) -> PublicationSubmissionRequest:
    return PublicationSubmissionRequest(
        PublicationAttempt("attempt-1", "schedule-1", platform, 1, datetime(2026, 1, 1, tzinfo=UTC)),
        PublishingAccountReference("account-1", platform),
        PostDraft(
            SelectedMediaReference("media-1", "video.mp4"), Caption("caption"), Hashtags(), SelectedPlatforms((platform,))
        ),
    )


def test_protocol_is_runtime_importable() -> None:
    assert PublishingPlatformAdapter.__name__ == "PublishingPlatformAdapter"


def test_adapter_capabilities_are_explicit_and_deterministic() -> None:
    adapter = FakePublishingPlatformAdapter(PublishingPlatform.TIKTOK)
    assert adapter.capabilities.platform is PublishingPlatform.TIKTOK
    assert adapter.capabilities.supports(PublishingAdapterOperation.SUBMIT)
    assert adapter.capabilities.operations == tuple(sorted(PublishingAdapterOperation, key=lambda item: item.value))


def test_request_requires_matching_selected_account_platform() -> None:
    request = _request()
    with pytest.raises(PublishingAdapterError, match="match account platform"):
        PublicationSubmissionRequest(
            PublicationAttempt("attempt-2", "schedule-1", PublishingPlatform.FACEBOOK, 1, datetime(2026, 1, 1, tzinfo=UTC)),
            request.account,
            request.draft,
        )


def test_adapter_validates_platform_without_network() -> None:
    adapter = FakePublishingPlatformAdapter(PublishingPlatform.YOUTUBE)
    assert adapter.validate_account(_request().account).is_valid
    result = adapter.validate_account(PublishingAccountReference("account-2", PublishingPlatform.FACEBOOK))
    assert not result.is_valid
    assert result.error_code == "platform_mismatch"


def test_validation_result_keeps_safe_errors_only() -> None:
    with pytest.raises(PublishingAdapterError, match="traceback"):
        AdapterValidationResult(False, "invalid", "Traceback detail")


def test_fake_submission_is_idempotent_and_does_not_retain_credentials() -> None:
    adapter = FakePublishingPlatformAdapter(PublishingPlatform.YOUTUBE)
    request = _request()
    credential = CredentialMaterial("not-for-output")
    first = adapter.submit(request, credential)
    second = adapter.submit(request, credential)
    assert first == second
    assert adapter.submitted_attempt_ids == ("attempt-1",)
    assert "not-for-output" not in repr(adapter)
    assert "not-for-output" not in repr(first)


def test_fake_adapter_queries_configured_result_and_cancels_idempotently() -> None:
    adapter = FakePublishingPlatformAdapter(PublishingPlatform.YOUTUBE)
    receipt = adapter.submit(_request(), CredentialMaterial("opaque"))
    result = PublicationResult("attempt-1", PublicationStatus.PUBLISHED, datetime(2026, 1, 1, tzinfo=UTC), "published-1")
    adapter.set_result(receipt, result)
    assert adapter.query_result(receipt) == result
    assert adapter.cancel(receipt)
    assert not adapter.cancel(receipt)


def test_unknown_or_cross_platform_receipts_fail_safely() -> None:
    adapter = FakePublishingPlatformAdapter(PublishingPlatform.YOUTUBE)
    with pytest.raises(PublishingAdapterError, match="does not belong"):
        adapter.query_result(PublicationSubmissionReceipt("receipt", "attempt", PublishingPlatform.FACEBOOK))
