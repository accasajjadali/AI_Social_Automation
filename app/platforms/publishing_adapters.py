"""Qt-free publishing-adapter contracts and deterministic test fakes.

This module defines no SDK client, HTTP implementation, or platform-specific
publishing behaviour.  Credential material is accepted only at the injected
submission boundary and is deliberately never retained by the fake adapter.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.domain.publishing import (
    PostDraft,
    PublicationAttempt,
    PublicationResult,
    PublishingAccountReference,
    PublishingDomainError,
    PublishingPlatform,
)
from app.security.publishing_credentials import CredentialMaterial


class PublishingAdapterError(PublishingDomainError):
    """Safe adapter-contract failure; it must never include credential data."""


def _identifier(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PublishingAdapterError(f"{field_name} is required.")
    return value


class PublishingAdapterOperation(StrEnum):
    ACCOUNT_VALIDATION = "account_validation"
    REQUEST_VALIDATION = "request_validation"
    SUBMIT = "submit"
    QUERY_RESULT = "query_result"
    CANCEL = "cancel"


@dataclass(frozen=True)
class PublishingAdapterCapabilities:
    """Explicit, deterministic operations supported by one platform adapter."""

    platform: PublishingPlatform
    operations: tuple[PublishingAdapterOperation, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "platform", PublishingPlatform.parse(self.platform))
        if not isinstance(self.operations, (tuple, list)) or not self.operations:
            raise PublishingAdapterError("Publishing adapter capabilities require operations.")
        if not all(isinstance(operation, PublishingAdapterOperation) for operation in self.operations):
            raise PublishingAdapterError("Publishing adapter operations must be explicit values.")
        if len(set(self.operations)) != len(self.operations):
            raise PublishingAdapterError("Duplicate publishing adapter operations are not allowed.")
        object.__setattr__(self, "operations", tuple(sorted(self.operations, key=lambda operation: operation.value)))

    def supports(self, operation: PublishingAdapterOperation) -> bool:
        return operation in self.operations


@dataclass(frozen=True)
class AdapterValidationResult:
    """Safe validation outcome without platform response or credential data."""

    is_valid: bool
    error_code: str | None = None
    error_message: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.is_valid, bool):
            raise PublishingAdapterError("Adapter validation state must be boolean.")
        if self.is_valid and (self.error_code is not None or self.error_message is not None):
            raise PublishingAdapterError("Successful adapter validation must not include an error.")
        if not self.is_valid:
            if not isinstance(self.error_code, str) or not self.error_code.strip():
                raise PublishingAdapterError("Failed adapter validation requires a safe error code.")
            if not isinstance(self.error_message, str) or not self.error_message.strip():
                raise PublishingAdapterError("Failed adapter validation requires a safe error message.")
        for value in (self.error_code, self.error_message):
            if value is not None and "traceback" in value.casefold():
                raise PublishingAdapterError("Adapter validation must not include traceback details.")


@dataclass(frozen=True)
class PublicationSubmissionRequest:
    """Validated adapter request that contains no credential material."""

    attempt: PublicationAttempt
    account: PublishingAccountReference
    draft: PostDraft

    def __post_init__(self) -> None:
        if not isinstance(self.attempt, PublicationAttempt):
            raise PublishingAdapterError("Publication submission requires an attempt.")
        if not isinstance(self.account, PublishingAccountReference):
            raise PublishingAdapterError("Publication submission requires an account reference.")
        if not isinstance(self.draft, PostDraft):
            raise PublishingAdapterError("Publication submission requires a post draft.")
        if self.attempt.platform is not self.account.platform:
            raise PublishingAdapterError("Publication attempt platform must match account platform.")
        if self.account.platform not in self.draft.platforms.values:
            raise PublishingAdapterError("Publication draft must select the account platform.")


@dataclass(frozen=True)
class PublicationSubmissionReceipt:
    """Opaque-safe reference used later for status query or cancellation."""

    receipt_id: str
    attempt_id: str
    platform: PublishingPlatform

    def __post_init__(self) -> None:
        object.__setattr__(self, "receipt_id", _identifier(self.receipt_id, "Publication receipt identifier"))
        object.__setattr__(self, "attempt_id", _identifier(self.attempt_id, "Publication attempt identifier"))
        object.__setattr__(self, "platform", PublishingPlatform.parse(self.platform))


class PublishingPlatformAdapter(Protocol):
    """Injected boundary for one platform; concrete adapters are outside S6.3."""

    @property
    def capabilities(self) -> PublishingAdapterCapabilities: ...

    def validate_account(self, account: PublishingAccountReference) -> AdapterValidationResult: ...

    def validate_submission(self, request: PublicationSubmissionRequest) -> AdapterValidationResult: ...

    def submit(
        self,
        request: PublicationSubmissionRequest,
        credential: CredentialMaterial,
    ) -> PublicationSubmissionReceipt: ...

    def query_result(self, receipt: PublicationSubmissionReceipt) -> PublicationResult | None: ...

    def cancel(self, receipt: PublicationSubmissionReceipt) -> bool: ...


class FakePublishingPlatformAdapter:
    """Deterministic in-memory adapter for tests; it performs no platform work."""

    def __init__(self, platform: PublishingPlatform) -> None:
        self._capabilities = PublishingAdapterCapabilities(
            PublishingPlatform.parse(platform),
            tuple(PublishingAdapterOperation),
        )
        self._receipts_by_attempt: dict[str, PublicationSubmissionReceipt] = {}
        self._results: dict[str, PublicationResult] = {}
        self._cancelled_receipts: set[str] = set()
        self.submitted_attempt_ids: tuple[str, ...] = ()

    @property
    def capabilities(self) -> PublishingAdapterCapabilities:
        return self._capabilities

    def validate_account(self, account: PublishingAccountReference) -> AdapterValidationResult:
        if not isinstance(account, PublishingAccountReference) or account.platform is not self._capabilities.platform:
            return AdapterValidationResult(False, "platform_mismatch", "Account is not configured for this platform.")
        return AdapterValidationResult(True)

    def validate_submission(self, request: PublicationSubmissionRequest) -> AdapterValidationResult:
        if not isinstance(request, PublicationSubmissionRequest) or request.account.platform is not self._capabilities.platform:
            return AdapterValidationResult(False, "platform_mismatch", "Submission does not target this platform.")
        return AdapterValidationResult(True)

    def submit(self, request: PublicationSubmissionRequest, credential: CredentialMaterial) -> PublicationSubmissionReceipt:
        if not isinstance(credential, CredentialMaterial):
            raise PublishingAdapterError("Publication submission requires opaque credential material.")
        validation = self.validate_submission(request)
        if not validation.is_valid:
            raise PublishingAdapterError(validation.error_message or "Publication submission is invalid.")
        receipt = self._receipts_by_attempt.get(request.attempt.attempt_id)
        if receipt is None:
            receipt = PublicationSubmissionReceipt(
                f"fake-{request.attempt.attempt_id}", request.attempt.attempt_id, self._capabilities.platform
            )
            self._receipts_by_attempt[request.attempt.attempt_id] = receipt
            self.submitted_attempt_ids = (*self.submitted_attempt_ids, request.attempt.attempt_id)
        return receipt

    def set_result(self, receipt: PublicationSubmissionReceipt, result: PublicationResult) -> None:
        self._require_receipt(receipt)
        if not isinstance(result, PublicationResult) or result.attempt_id != receipt.attempt_id:
            raise PublishingAdapterError("Publication result must match the receipt attempt.")
        self._results[receipt.receipt_id] = result

    def query_result(self, receipt: PublicationSubmissionReceipt) -> PublicationResult | None:
        self._require_receipt(receipt)
        return self._results.get(receipt.receipt_id)

    def cancel(self, receipt: PublicationSubmissionReceipt) -> bool:
        self._require_receipt(receipt)
        if receipt.receipt_id in self._cancelled_receipts:
            return False
        self._cancelled_receipts.add(receipt.receipt_id)
        return True

    def _require_receipt(self, receipt: PublicationSubmissionReceipt) -> None:
        if not isinstance(receipt, PublicationSubmissionReceipt) or receipt.platform is not self._capabilities.platform:
            raise PublishingAdapterError("Publication receipt does not belong to this adapter.")
        known = self._receipts_by_attempt.get(receipt.attempt_id)
        if known != receipt:
            raise PublishingAdapterError("Publication receipt is unknown.")
