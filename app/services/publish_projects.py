"""Pure contracts and repository-data builders for cross-platform publishing.

This module intentionally does *not* validate permissions, account ownership or
connection state, files, extensions, or any external resource.  It performs no
database, repository, queue, scheduler, credential, or network operation.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field, StrictBool, field_validator, model_validator


PLATFORM_ORDER = ("youtube", "facebook", "instagram", "tiktok")
YOUTUBE_PRIVACY = {"private", "unlisted", "public"}
TIKTOK_PRIVACY = {"private", "friends", "public"}
YOUTUBE_TITLE_MAX_LENGTH = 100
FACEBOOK_TITLE_MAX_LENGTH = 255
FACEBOOK_CAPTION_MAX_LENGTH = 63_206
INSTAGRAM_CAPTION_MAX_LENGTH = 2_200
TIKTOK_CAPTION_MAX_LENGTH = 2_200
DEFAULT_MAX_ATTEMPTS = 3


def _required_text(value: str, field_name: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{field_name} is required")
    return value


def _normalise_unique(values: list[str]) -> list[str]:
    normalised: list[str] = []
    for value in values:
        clean = value.strip()
        if clean and clean not in normalised:
            normalised.append(clean)
    return normalised


class _AccountSelection(BaseModel):
    social_account_id: str

    @field_validator("social_account_id")
    @classmethod
    def account_id_is_present(cls, value: str) -> str:
        return _required_text(value, "social_account_id")


class YouTubeSelection(_AccountSelection):
    title: str
    category_id: str
    file_size_bytes: int
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    privacy_status: str = "private"
    made_for_kids: StrictBool = False
    local_thumbnail_path: str | None = None
    playlist_ids: list[str] = Field(default_factory=list)
    max_attempts: int = DEFAULT_MAX_ATTEMPTS

    @field_validator("title", "category_id")
    @classmethod
    def required_youtube_text(cls, value: str, info) -> str:
        value = _required_text(value, info.field_name)
        if info.field_name == "title" and len(value) > YOUTUBE_TITLE_MAX_LENGTH:
            raise ValueError("YouTube title is too long")
        return value

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str) -> str:
        return value.strip()

    @field_validator("privacy_status")
    @classmethod
    def valid_privacy(cls, value: str) -> str:
        value = value.strip()
        if value not in YOUTUBE_PRIVACY:
            raise ValueError("YouTube privacy is invalid")
        return value

    @field_validator("file_size_bytes")
    @classmethod
    def positive_file_size(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("file_size_bytes must be positive")
        return value

    @field_validator("max_attempts")
    @classmethod
    def positive_max_attempts(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("max_attempts must be positive")
        return value

    @field_validator("tags", "playlist_ids")
    @classmethod
    def normalise_lists(cls, value: list[str]) -> list[str]:
        return _normalise_unique(value)

    @field_validator("local_thumbnail_path")
    @classmethod
    def trim_thumbnail_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class FacebookSelection(_AccountSelection):
    title: str = ""
    caption: str = ""
    max_attempts: int = DEFAULT_MAX_ATTEMPTS

    @model_validator(mode="after")
    def valid_facebook_text(self) -> "FacebookSelection":
        self.title = self.title.strip()
        self.caption = self.caption.strip()
        if not self.title and not self.caption:
            raise ValueError("A Facebook title or caption is required")
        if len(self.title) > FACEBOOK_TITLE_MAX_LENGTH or len(self.caption) > FACEBOOK_CAPTION_MAX_LENGTH:
            raise ValueError("Facebook title or caption is too long")
        if self.max_attempts <= 0:
            raise ValueError("max_attempts must be positive")
        return self


class InstagramSelection(_AccountSelection):
    caption: str
    max_attempts: int = DEFAULT_MAX_ATTEMPTS

    @model_validator(mode="after")
    def valid_instagram_caption(self) -> "InstagramSelection":
        self.caption = self.caption.strip()
        if not self.caption or len(self.caption) > INSTAGRAM_CAPTION_MAX_LENGTH:
            raise ValueError("Instagram caption is invalid")
        if self.max_attempts <= 0:
            raise ValueError("max_attempts must be positive")
        return self


class TikTokSelection(BaseModel):
    connected_account_id: str
    caption: str = ""
    privacy_level: str = "private"
    allow_comments: StrictBool = False
    allow_duet: StrictBool = False
    allow_stitch: StrictBool = False
    user_confirmed: StrictBool = False
    music_usage_confirmed: StrictBool = False

    @model_validator(mode="after")
    def valid_tiktok_values(self) -> "TikTokSelection":
        self.connected_account_id = _required_text(self.connected_account_id, "connected_account_id")
        self.caption = self.caption.strip()
        if len(self.caption) > TIKTOK_CAPTION_MAX_LENGTH:
            raise ValueError("TikTok caption is too long")
        self.privacy_level = self.privacy_level.strip()
        if self.privacy_level not in TIKTOK_PRIVACY:
            raise ValueError("TikTok privacy is invalid")
        return self


class PublishProjectRequest(BaseModel):
    workspace_id: str
    title: str
    source_media_path: str
    description: str | None = None
    project_id: str | None = None
    platforms: dict[str, dict[str, Any]]

    @model_validator(mode="after")
    def valid(self) -> "PublishProjectRequest":
        self.workspace_id = _required_text(self.workspace_id, "workspace_id")
        self.title = _required_text(self.title, "title")
        self.source_media_path = _required_text(self.source_media_path, "source_media_path")
        if self.description is not None:
            self.description = self.description.strip()
        if self.project_id is not None:
            self.project_id = _required_text(self.project_id, "project_id")
        if not self.platforms:
            raise ValueError("at least one platform is required")
        if any(name not in PLATFORM_ORDER for name in self.platforms):
            raise ValueError("unsupported platform")
        models = {
            "youtube": YouTubeSelection,
            "facebook": FacebookSelection,
            "instagram": InstagramSelection,
            "tiktok": TikTokSelection,
        }
        self.platforms = {
            name: models[name].model_validate(self.platforms[name]).model_dump()
            for name in PLATFORM_ORDER
            if name in self.platforms
        }
        return self


class PublishProjectResult(BaseModel):
    """Future orchestration result; deliberately contains no secret fields."""

    publish_project: object | None = None
    uploads: dict[str, list[object]] = Field(default_factory=dict)
    items: list[object] = Field(default_factory=list)


def validate_publish_project(request: PublishProjectRequest) -> PublishProjectRequest:
    """Return the already-normalised request without any persistence or I/O."""

    return request


def build_publish_project_data(request: PublishProjectRequest) -> dict[str, Any]:
    return {
        "workspace_id": request.workspace_id,
        "source_media_path": request.source_media_path,
        "title": request.title,
        "description": request.description,
        "status": "pending",
    }


def build_youtube_upload_data(request: PublishProjectRequest, selection: YouTubeSelection) -> dict[str, Any]:
    playlist_ids = selection.playlist_ids
    return {
        "workspace_id": request.workspace_id,
        "project_id": request.project_id,
        "social_account_id": selection.social_account_id,
        "local_video_path": request.source_media_path,
        "local_thumbnail_path": selection.local_thumbnail_path,
        "thumbnail_status": "pending" if selection.local_thumbnail_path else "not_requested",
        "playlist_ids_json": json.dumps(playlist_ids),
        "playlist_results_json": json.dumps({item: {"status": "pending"} for item in playlist_ids}),
        "title": selection.title,
        "description": selection.description,
        "tags_json": json.dumps(selection.tags),
        "category_id": selection.category_id,
        "privacy_status": selection.privacy_status,
        "made_for_kids": selection.made_for_kids,
        "file_size_bytes": selection.file_size_bytes,
        "max_attempts": selection.max_attempts,
        "upload_status": "queued",
    }


def build_facebook_upload_data(request: PublishProjectRequest, selection: FacebookSelection) -> dict[str, Any]:
    return {
        "workspace_id": request.workspace_id,
        "project_id": request.project_id,
        "social_account_id": selection.social_account_id,
        "local_video_path": request.source_media_path,
        "title": selection.title,
        "caption": selection.caption,
        "max_attempts": selection.max_attempts,
        "upload_status": "queued",
    }


def build_instagram_upload_data(request: PublishProjectRequest, selection: InstagramSelection) -> dict[str, Any]:
    return {
        "workspace_id": request.workspace_id,
        "project_id": request.project_id,
        "social_account_id": selection.social_account_id,
        "local_video_path": request.source_media_path,
        "caption": selection.caption,
        "max_attempts": selection.max_attempts,
        "upload_status": "queued",
    }


def build_tiktok_upload_data(request: PublishProjectRequest, selection: TikTokSelection) -> dict[str, Any]:
    if not selection.user_confirmed or not selection.music_usage_confirmed:
        raise ValueError("TikTok upload and music-usage confirmation are required")
    return {
        "workspace_id": request.workspace_id,
        "project_id": request.project_id,
        "connected_account_id": selection.connected_account_id,
        "local_file_path": request.source_media_path,
        "caption": selection.caption,
        "privacy_level": selection.privacy_level,
        "allow_comments": selection.allow_comments,
        "allow_duet": selection.allow_duet,
        "allow_stitch": selection.allow_stitch,
        "user_confirmed": selection.user_confirmed,
        "music_usage_confirmed": selection.music_usage_confirmed,
        "status": "queued",
        "progress": 0,
        "attempts": 0,
    }


def build_publish_project_item_data(publish_project_id: str, platform: str, platform_upload_id: str) -> dict[str, str]:
    if platform not in PLATFORM_ORDER:
        raise ValueError("unsupported platform")
    return {
        "publish_project_id": _required_text(publish_project_id, "publish_project_id"),
        "platform": platform,
        "platform_upload_id": _required_text(platform_upload_id, "platform_upload_id"),
    }


class QueueFanOutError(RuntimeError):
    def __init__(self, message: str, result: dict[str, Any]):
        super().__init__(message)
        self.result = result


class PublishProjectService:
    """Persist a YouTube-only publish project atomically.

    The injected repositories must support the existing ``session=`` and
    ``commit=False`` contract.  This service deliberately does not perform
    account, permission, filesystem, credential, queue, or network checks.
    """

    def __init__(self, session_factory, publish_projects, publish_project_items, youtube_uploads, facebook_uploads=None, instagram_uploads=None, tiktok_uploads=None, queue=None, jobs=None):
        self.session_factory = session_factory
        self.publish_projects = publish_projects
        self.publish_project_items = publish_project_items
        self.youtube_uploads = youtube_uploads
        self.facebook_uploads = facebook_uploads
        self.instagram_uploads = instagram_uploads
        self.tiktok_uploads = tiktok_uploads
        self.queue = queue
        self.jobs = jobs

    def _platform_definition(self, platform: str):
        definitions = {
            "youtube": (YouTubeSelection, build_youtube_upload_data, self.youtube_uploads),
            "facebook": (FacebookSelection, build_facebook_upload_data, self.facebook_uploads),
            "instagram": (InstagramSelection, build_instagram_upload_data, self.instagram_uploads),
            "tiktok": (TikTokSelection, build_tiktok_upload_data, self.tiktok_uploads),
        }
        selection_type, builder, repository = definitions[platform]
        if repository is None:
            raise RuntimeError(f"{platform} publish-project repository is not configured")
        return selection_type, builder, repository

    def create(self, request: PublishProjectRequest) -> PublishProjectResult:
        request = validate_publish_project(request)
        project_data = build_publish_project_data(request)
        pending = []
        for platform in PLATFORM_ORDER:
            if platform in request.platforms:
                selection_type, builder, repository = self._platform_definition(platform)
                selection = selection_type.model_validate(request.platforms[platform])
                pending.append((platform, builder(request, selection), repository))
        with self.session_factory() as session:
            with session.begin():
                publish_project = self.publish_projects.create(session=session, commit=False, **project_data)
                uploads, items = {}, []
                for platform, upload_data, repository in pending:
                    upload = repository.create(session=session, commit=False, **upload_data)
                    item = self.publish_project_items.create(session=session, commit=False, **build_publish_project_item_data(publish_project.id, platform, upload.id))
                    uploads[platform] = [upload]
                    items.append(item)
        return PublishProjectResult(publish_project=publish_project, uploads=uploads, items=items)

    def create_youtube_only(self, request: PublishProjectRequest) -> PublishProjectResult:
        request = validate_publish_project(request)
        if list(request.platforms) != ["youtube"]:
            raise ValueError("This operation supports exactly one YouTube platform selection")

        return self.create(request)

    @staticmethod
    def _queue_details(platform, upload):
        account_id = getattr(upload, "social_account_id", None) or getattr(upload, "connected_account_id")
        return f"{platform}_upload_video", {"workspace_id": upload.workspace_id, "social_account_id": account_id, f"{platform}_upload_id": upload.id}

    def fan_out_queue(self, result, user, workspace, project=None):
        if self.queue is None or self.jobs is None:
            raise RuntimeError("Publish-project queue fan-out is not configured")
        if workspace.id != result.publish_project.workspace_id:
            raise ValueError("Workspace does not belong to publish project")
        outcome = {"queued": {}, "existing": {}, "failed": {}}
        for platform in PLATFORM_ORDER:
            for upload in result.uploads.get(platform, []):
                job_type, payload = self._queue_details(platform, upload)
                existing = None
                for job in self.jobs.list(workspace.id, job_type=job_type, limit=10_000):
                    try: job_payload = json.loads(job.payload_json)
                    except (TypeError, ValueError): continue
                    if job_payload == payload:
                        existing = job; break
                if existing:
                    outcome["existing"][platform] = existing.id; continue
                try: job = self.queue.enqueue(user, workspace, job_type, payload, project=project)
                except Exception as error:
                    outcome["failed"][platform] = str(error)
                    raise QueueFanOutError("Publish-project queue fan-out failed", outcome) from error
                outcome["queued"][platform] = job.id
        return outcome
