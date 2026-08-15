"""Explicit one-shot upload of one prepared private YouTube pilot."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.platforms.youtube_adapter import (
    GoogleApiYouTubeTransport,
    YouTubeCompletion,
    YouTubeProgress,
    YouTubeTransportRequest,
)
from app.security.publishing_credentials import CredentialReference


class FolderPrivatePilotUploadError(ValueError):
    """Sanitized one-shot pilot failure."""


class FolderPrivatePilotUploadService:
    """Upload one prepared record once; never batch, schedule, or retry automatically."""

    def __init__(self, *, workspace_id, preparation, accounts, connections, credentials,
                 uploads, transport, now=None, attempt_id=None):
        self.workspace_id = workspace_id
        self.preparation = preparation
        self.accounts = accounts
        self.connections = connections
        self.credentials = credentials
        self.uploads = uploads
        self.transport = transport
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.attempt_id = attempt_id or (lambda upload: f"folder-private-pilot-{upload.id}")

    def readiness(self, mapping_id: str, source_file_id: str) -> tuple[bool, str]:
        upload = self.preparation.status(mapping_id, source_file_id)
        if upload is None:
            return False, "Prepare the private YouTube pilot first."
        if upload.upload_status == "completed":
            return False, "The private pilot is already uploaded."
        if upload.upload_status != "pending" or upload.attempt_count:
            return False, "This pilot cannot be submitted automatically again."
        account = self.accounts.get(self.workspace_id, upload.social_account_id)
        if account is None or account.platform != "youtube" or account.status != "connected" or not account.channel_id:
            return False, "Reconnect the exact YouTube channel first."
        connection = self.connections.get(self.workspace_id, account.id)
        if connection is None:
            return False, "Reconnect the exact YouTube channel first."
        reference = CredentialReference(
            connection.credential_id,
            PublishingAccountReference(account.id, PublishingPlatform.YOUTUBE),
        )
        if not self.credentials.availability(reference).is_available:
            return False, "Reconnect the exact YouTube channel first."
        if self.transport is None:
            return False, "YouTube transport is unavailable on this device."
        return True, "Ready for one explicitly confirmed private upload."

    def execute_once(
        self, mapping_id: str, source_file_id: str, *, confirmed: bool,
        publish_at: datetime | None = None,
    ):
        if confirmed is not True:
            raise FolderPrivatePilotUploadError("Explicit confirmation is required.")
        if publish_at is not None and (
            not isinstance(publish_at, datetime)
            or publish_at.tzinfo is None
            or publish_at <= self.now()
        ):
            raise FolderPrivatePilotUploadError(
                "Scheduled public publishing requires a future posting time."
            )
        ready, message = self.readiness(mapping_id, source_file_id)
        if not ready:
            raise FolderPrivatePilotUploadError(message)
        upload = self.preparation.status(mapping_id, source_file_id)
        account = self.accounts.get(self.workspace_id, upload.social_account_id)
        connection = self.connections.get(self.workspace_id, account.id)
        reference = CredentialReference(
            connection.credential_id,
            PublishingAccountReference(account.id, PublishingPlatform.YOUTUBE),
        )
        retrieval = self.credentials.retrieve(reference)
        if retrieval.material is None:
            raise FolderPrivatePilotUploadError("Reconnect the exact YouTube channel first.")
        path = Path(upload.local_video_path)
        if (not path.is_file() or path.stat().st_size <= 0 or
                upload.privacy_status != "private" or upload.job_id is not None):
            raise FolderPrivatePilotUploadError("The prepared private pilot is no longer eligible.")

        upload.upload_status = "uploading"
        upload.attempt_count = 1
        upload.safe_error_message = None
        self.uploads.save(upload)
        try:
            if self.transport.channel_id(retrieval.material) != account.channel_id:
                raise FolderPrivatePilotUploadError(
                    "The authorized YouTube channel does not match this mapping."
                )
            session = self.transport.begin_resumable(
                YouTubeTransportRequest(
                    path, upload.title, upload.description, "private",
                    self.attempt_id(upload), publish_at=publish_at,
                ),
                retrieval.material,
            )
            while True:
                event = session.next_chunk()
                if isinstance(event, YouTubeProgress):
                    upload.upload_progress = event.completed_percent
                    self.uploads.save(upload)
                    continue
                if not isinstance(event, YouTubeCompletion) or event.privacy != "private":
                    raise FolderPrivatePilotUploadError(
                        "YouTube did not confirm a private upload."
                    )
                if publish_at is None:
                    verifier = getattr(self.transport, "verify_private_video", None)
                    verified = bool(callable(verifier) and verifier(
                        event.video_id, account.channel_id, retrieval.material
                    ))
                    verification_message = "The private YouTube upload could not be verified."
                else:
                    verifier = getattr(self.transport, "verify_scheduled_video", None)
                    verified = bool(callable(verifier) and verifier(
                        event.video_id, account.channel_id, publish_at,
                        retrieval.material,
                    ))
                    verification_message = (
                        "The scheduled public YouTube release could not be verified."
                    )
                if not verified:
                    raise FolderPrivatePilotUploadError(verification_message)
                upload.youtube_video_id = event.video_id
                upload.youtube_video_url = f"https://www.youtube.com/watch?v={event.video_id}"
                upload.youtube_privacy_status = "private"
                upload.upload_status = "completed"
                upload.upload_progress = 100
                upload.bytes_uploaded = upload.file_size_bytes
                upload.completed_at = self.now()
                self.uploads.save(upload)
                return self.uploads.get_any(upload.id)
        except FolderPrivatePilotUploadError:
            upload.upload_status = "interrupted"
            upload.safe_error_message = (
                "Private pilot outcome requires manual review; automatic retry is disabled."
            )
            self.uploads.save(upload)
            raise
        except Exception:
            upload.upload_status = "interrupted"
            upload.safe_error_message = (
                "Private pilot outcome requires manual review; automatic retry is disabled."
            )
            self.uploads.save(upload)
            raise FolderPrivatePilotUploadError(
                "Private pilot did not complete safely. Automatic retry is disabled."
            ) from None


def build_google_private_pilot_transport():
    """Create the inert transport; Google imports and network start only on execution."""

    def service_factory(material):
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        credentials = Credentials.from_authorized_user_info(json.loads(material.reveal()))
        return build("youtube", "v3", credentials=credentials, cache_discovery=False)

    def media_factory(path, *, resumable):
        from googleapiclient.http import MediaFileUpload
        return MediaFileUpload(path, resumable=resumable)

    return GoogleApiYouTubeTransport(
        service_factory=service_factory,
        media_upload_factory=media_factory,
    )
