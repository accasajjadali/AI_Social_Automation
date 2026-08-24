"""Injected, offline-safe YouTube publishing adapter.

There is deliberately no Google SDK or HTTP implementation here.  A future
approved transport can implement these narrow contracts.  Normal desktop
composition does not inject this adapter and cannot dispatch it.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Callable, Protocol

from app.application.youtube_format import YouTubeFormatPreference, classify_youtube_format
from app.domain.publishing import PublicationResult, PublicationStatus, PublishingAccountReference, PublishingPlatform
from app.platforms.publishing_adapters import (
    AdapterValidationResult, PublicationSubmissionReceipt, PublicationSubmissionRequest,
    PublishingAdapterCapabilities, PublishingAdapterOperation,
)
from app.security.publishing_credentials import CredentialMaterial, CredentialReference


class YouTubeAdapterError(RuntimeError):
    def __init__(self, code: str, message: str, *, retryable: bool = False):
        self.code, self.retryable = code, retryable
        super().__init__(message)


def sanitize_youtube_error(error: object) -> tuple[str, str, bool]:
    """Map untrusted transport failures into one safe, non-secret result."""
    status = getattr(error, "status", None)
    text = str(error).casefold()
    if status in {408, 429, 500, 502, 503, 504} or any(word in text for word in ("timeout", "temporar", "unavailable", "rate limit")):
        return "youtube_temporary", "YouTube is temporarily unavailable. Retry later.", True
    if status in {401, 403} or "unauthor" in text or "forbidden" in text:
        return "youtube_authorization", "YouTube authorization needs reconnection.", False
    if status in {400, 404, 413, 422} or any(word in text for word in ("invalid", "rejected", "unsupported")):
        return "youtube_rejected", "YouTube rejected this publication request.", False
    return "youtube_failed", "YouTube publication could not be completed safely.", False


@dataclass(frozen=True)
class YouTubePublishConfiguration:
    channel_id: str
    title: str
    description: str = ""
    privacy: str = "private"
    made_for_kids: bool = False
    format_preference: YouTubeFormatPreference = YouTubeFormatPreference.AUTO
    active_content_id_claim: bool = False

    def __post_init__(self):
        if not isinstance(self.channel_id, str) or not self.channel_id.strip(): raise ValueError("YouTube channel identity is required.")
        if not isinstance(self.title, str) or not self.title.strip() or len(self.title.strip()) > 100: raise ValueError("YouTube title must be 1 to 100 characters.")
        if not isinstance(self.description, str): raise ValueError("YouTube description must be text.")
        if self.privacy not in {"private", "unlisted", "public"}: raise ValueError("YouTube privacy must be private, unlisted, or public.")
        if not isinstance(self.made_for_kids, bool): raise ValueError("YouTube audience setting must be boolean.")
        object.__setattr__(self, "format_preference", YouTubeFormatPreference(self.format_preference))
        if not isinstance(self.active_content_id_claim, bool): raise ValueError("Content ID claim state must be boolean.")


@dataclass(frozen=True)
class YouTubeTransportRequest:
    media_path: Path
    title: str
    description: str
    privacy: str
    idempotency_key: str
    content_format: str = "unverified"
    publish_at: datetime | None = None
    made_for_kids: bool = False

    def __post_init__(self):
        if not isinstance(self.made_for_kids, bool):
            raise ValueError("YouTube audience setting must be boolean.")
        if self.publish_at is not None and (
            not isinstance(self.publish_at, datetime)
            or self.publish_at.tzinfo is None
        ):
            raise ValueError("YouTube scheduled publication time must be offset-aware.")


@dataclass(frozen=True)
class YouTubeProgress:
    completed_percent: int
    def __post_init__(self):
        if isinstance(self.completed_percent, bool) or not isinstance(self.completed_percent, int) or not 0 <= self.completed_percent <= 100: raise ValueError("Progress must be 0 to 100.")


@dataclass(frozen=True)
class YouTubeCompletion:
    video_id: str
    privacy: str
    def __post_init__(self):
        if not isinstance(self.video_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", self.video_id): raise ValueError("YouTube response has no safe video identifier.")
        if self.privacy not in {"private", "unlisted", "public"}: raise ValueError("YouTube response privacy is invalid.")


class YouTubeUploadSession(Protocol):
    def next_chunk(self) -> YouTubeProgress | YouTubeCompletion: ...
    def cancel(self) -> bool: ...


class YouTubePublishingTransport(Protocol):
    def channel_id(self, credential: CredentialMaterial) -> str: ...
    def begin_resumable(self, request: YouTubeTransportRequest, credential: CredentialMaterial) -> YouTubeUploadSession: ...


class GoogleApiResumableSession:
    """Adapt one Google API resumable request without persisting responses."""
    def __init__(self, request): self._request, self._cancelled = request, False
    def next_chunk(self):
        if self._cancelled: raise YouTubeAdapterError("upload_cancelled", "YouTube upload was cancelled.")
        status, response = self._request.next_chunk()
        if response is not None:
            identifier = response.get("id") if isinstance(response, dict) else None
            privacy = response.get("status", {}).get("privacyStatus") if isinstance(response, dict) and isinstance(response.get("status"), dict) else None
            if not isinstance(identifier, str) or not isinstance(privacy, str): raise YouTubeAdapterError("youtube_response_invalid", "YouTube returned an invalid upload response.")
            return YouTubeCompletion(identifier, privacy)
        progress = getattr(status, "progress", lambda: None)()
        if not isinstance(progress, (int, float)) or isinstance(progress, bool): raise YouTubeAdapterError("youtube_response_invalid", "YouTube returned an invalid upload response.")
        return YouTubeProgress(max(0, min(100, int(progress * 100))))
    def cancel(self):
        if self._cancelled: return False
        self._cancelled = True; return True


class GoogleApiYouTubeTransport:
    """Real Google-client transport, inert until explicitly injected/enabled.

    The service factory is responsible for turning opaque in-memory credential
    material into an authorized client. No GUI, queue, or controller imports
    Google API code; normal desktop composition does not construct this class.
    """
    def __init__(self, *, service_factory, media_upload_factory, timeout_seconds: int = 60):
        if not callable(service_factory) or not callable(media_upload_factory): raise ValueError("Google transport factories are required.")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= 120: raise ValueError("YouTube transport timeout must be 1 to 120 seconds.")
        self._service_factory, self._media_upload_factory, self.timeout_seconds = service_factory, media_upload_factory, timeout_seconds
    def _service(self, credential):
        return self._service_factory(credential)
    def channel_id(self, credential):
        try:
            response = self._service(credential).channels().list(part="id", mine=True).execute()
            items = response.get("items") if isinstance(response, dict) else None
            identifier = items[0].get("id") if isinstance(items, list) and items and isinstance(items[0], dict) else None
            if not isinstance(identifier, str) or not identifier: raise YouTubeAdapterError("channel_invalid", "YouTube channel verification failed.")
            return identifier
        except YouTubeAdapterError: raise
        except Exception as error:
            code, message, retryable = sanitize_youtube_error(error); raise YouTubeAdapterError(code, message, retryable=retryable) from None
    def begin_resumable(self, request, credential):
        if request.privacy != "private": raise YouTubeAdapterError("youtube_privacy", "Controlled YouTube pilots require private visibility.")
        try:
            media = self._media_upload_factory(str(request.media_path), resumable=True)
            status = {"privacyStatus": "private", "selfDeclaredMadeForKids": request.made_for_kids}
            if request.publish_at is not None:
                status["publishAt"] = (
                    request.publish_at.astimezone(timezone.utc)
                    .isoformat()
                    .replace("+00:00", "Z")
                )
            body = {
                "snippet": {"title": request.title, "description": request.description},
                "status": status,
            }
            operation = self._service(credential).videos().insert(part="snippet,status", body=body, media_body=media)
            return GoogleApiResumableSession(operation)
        except YouTubeAdapterError: raise
        except Exception as error:
            code, message, retryable = sanitize_youtube_error(error); raise YouTubeAdapterError(code, message, retryable=retryable) from None

    def verify_private_video(self, video_id, expected_channel_id, credential):
        """Verify only the safe pilot completion fields after one upload."""
        try:
            response = self._service(credential).videos().list(part="id,status,snippet", id=video_id).execute()
            items = response.get("items") if isinstance(response, dict) else None
            item = items[0] if isinstance(items, list) and items and isinstance(items[0], dict) else None
            status = item.get("status") if item else None; snippet = item.get("snippet") if item else None
            if item is None or item.get("id") != video_id or not isinstance(status, dict) or status.get("privacyStatus") != "private" or not isinstance(snippet, dict) or snippet.get("channelId") != expected_channel_id:
                raise YouTubeAdapterError("pilot_verification_failed", "The private pilot result could not be verified.")
            return True
        except YouTubeAdapterError: raise
        except Exception as error:
            code, message, retryable = sanitize_youtube_error(error); raise YouTubeAdapterError(code, message, retryable=retryable) from None

    def verify_scheduled_video(
        self, video_id, expected_channel_id, publish_at, credential
    ):
        """Verify exact channel, private staging, and native public release time."""
        try:
            response = self._service(credential).videos().list(
                part="id,status,snippet", id=video_id
            ).execute()
            items = response.get("items") if isinstance(response, dict) else None
            item = (
                items[0]
                if isinstance(items, list) and items and isinstance(items[0], dict)
                else None
            )
            status = item.get("status") if item else None
            snippet = item.get("snippet") if item else None
            actual_text = status.get("publishAt") if isinstance(status, dict) else None
            try:
                actual = datetime.fromisoformat(actual_text.replace("Z", "+00:00"))
            except (AttributeError, ValueError):
                actual = None
            expected = publish_at.astimezone(timezone.utc)
            if (
                item is None
                or item.get("id") != video_id
                or not isinstance(status, dict)
                or status.get("privacyStatus") != "private"
                or not isinstance(snippet, dict)
                or snippet.get("channelId") != expected_channel_id
                or actual is None
                or actual.astimezone(timezone.utc) != expected
            ):
                raise YouTubeAdapterError(
                    "schedule_verification_failed",
                    "The scheduled YouTube result could not be verified.",
                )
            return True
        except YouTubeAdapterError:
            raise
        except Exception as error:
            code, message, retryable = sanitize_youtube_error(error)
            raise YouTubeAdapterError(code, message, retryable=retryable) from None


class YouTubePublishingAdapter:
    """Adapter using a supplied transport; disabled unless explicitly enabled."""
    def __init__(self, *, credentials, credential_reference: Callable[[PublishingAccountReference], CredentialReference],
                 configuration: Callable[[PublicationSubmissionRequest], YouTubePublishConfiguration], transport: YouTubePublishingTransport | None = None,
                 enabled: bool = False, now: Callable[[], datetime] | None = None, media_probe=None,
                 require_format_verification: bool = False):
        self.credentials, self.credential_reference, self.configuration = credentials, credential_reference, configuration
        self.transport, self.enabled, self.now = transport, enabled, now or (lambda: datetime.now(timezone.utc))
        self.media_probe = media_probe
        if not isinstance(require_format_verification, bool):
            raise ValueError("Format verification requirement must be boolean.")
        self.require_format_verification = require_format_verification
        self._receipts: dict[str, PublicationSubmissionReceipt] = {}; self._results = {}; self._sessions = {}

    @property
    def capabilities(self):
        return PublishingAdapterCapabilities(PublishingPlatform.YOUTUBE, tuple(PublishingAdapterOperation))

    def validate_account(self, account):
        if not isinstance(account, PublishingAccountReference) or account.platform is not PublishingPlatform.YOUTUBE:
            return AdapterValidationResult(False, "platform_mismatch", "Account is not configured for YouTube.")
        if not self.enabled or self.transport is None:
            return AdapterValidationResult(False, "youtube_unavailable", "YouTube publishing is not configured on this device.")
        return AdapterValidationResult(True)

    def validate_submission(self, request):
        if not isinstance(request, PublicationSubmissionRequest): return AdapterValidationResult(False, "request_invalid", "YouTube publication request is invalid.")
        path = request.draft.media.local_path
        if not path.is_file(): return AdapterValidationResult(False, "media_unavailable", "The selected media file is unavailable.")
        if path.suffix.lower() not in {".mp4", ".mov", ".m4v"}: return AdapterValidationResult(False, "media_unsupported", "The selected media type is unsupported by YouTube.")
        try:
            configuration = self.configuration(request)
            if self.media_probe is None:
                if self.require_format_verification:
                    return AdapterValidationResult(False, "youtube_format_unverified", "YouTube format verification is unavailable.")
            else:
                decision = classify_youtube_format(
                    self.media_probe.probe(path).metadata,
                    preference=configuration.format_preference,
                    active_content_id_claim=configuration.active_content_id_claim,
                )
                if decision.requires_review:
                    code = "youtube_content_id_review" if decision.content_id_warning else "youtube_format_review"
                    return AdapterValidationResult(False, code, decision.content_id_warning or decision.reason)
        except (TypeError, ValueError, OSError):
            return AdapterValidationResult(False, "youtube_metadata", "YouTube publication metadata is invalid.")
        except Exception:
            return AdapterValidationResult(False, "youtube_format_unverified", "YouTube format verification is unavailable.")
        return AdapterValidationResult(True)

    def submit(self, request, credential):
        """Port-compatible method; material remains an opaque adapter argument."""
        return self._submit(request, credential)

    def submit_from_reference(self, request, reference):
        """Preferred orchestration path: resolve only inside this adapter."""
        retrieved = self.credentials.retrieve(reference)
        if getattr(retrieved, "material", None) is None:
            raise YouTubeAdapterError("credential_missing", "YouTube credentials are unavailable.")
        return self._submit(request, retrieved.material)

    def _submit(self, request, credential):
        validation = self.validate_account(request.account)
        if not validation.is_valid: raise YouTubeAdapterError(validation.error_code or "youtube_unavailable", validation.error_message or "YouTube is unavailable.")
        validation = self.validate_submission(request)
        if not validation.is_valid: raise YouTubeAdapterError(validation.error_code or "request_invalid", validation.error_message or "YouTube request is invalid.")
        known = self._receipts.get(request.attempt.attempt_id)
        if known is not None: return known
        config = self.configuration(request)
        try:
            actual_channel = self.transport.channel_id(credential)
            if actual_channel != config.channel_id: raise YouTubeAdapterError("channel_mismatch", "The authenticated channel does not match this connected account.")
            content_format = "unverified"
            if self.media_probe is not None:
                decision = classify_youtube_format(
                    self.media_probe.probe(request.draft.media.local_path).metadata,
                    preference=config.format_preference,
                    active_content_id_claim=config.active_content_id_claim,
                )
                content_format = decision.selected_format.value
            session = self.transport.begin_resumable(YouTubeTransportRequest(
                request.draft.media.local_path,
                config.title.strip(),
                config.description.strip(),
                config.privacy,
                request.attempt.attempt_id,
                content_format,
                made_for_kids=config.made_for_kids,
            ), credential)
            while True:
                event = session.next_chunk()
                if isinstance(event, YouTubeCompletion):
                    receipt = PublicationSubmissionReceipt(f"youtube-{request.attempt.attempt_id}", request.attempt.attempt_id, PublishingPlatform.YOUTUBE)
                    self._receipts[request.attempt.attempt_id] = receipt; self._sessions[receipt.receipt_id] = session
                    self._results[receipt.receipt_id] = PublicationResult(request.attempt.attempt_id, PublicationStatus.PUBLISHED, self.now(), external_publication_id=event.video_id)
                    return receipt
                if not isinstance(event, YouTubeProgress): raise YouTubeAdapterError("youtube_response_invalid", "YouTube returned an invalid upload response.")
        except YouTubeAdapterError: raise
        except Exception as error:
            code, message, retryable = sanitize_youtube_error(error); raise YouTubeAdapterError(code, message, retryable=retryable) from None

    def query_result(self, receipt): return self._results.get(receipt.receipt_id)
    def cancel(self, receipt):
        session = self._sessions.get(receipt.receipt_id)
        return bool(session and session.cancel())
