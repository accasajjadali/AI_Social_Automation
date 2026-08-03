"""Central local-only publishing preflight policy."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.domain.publishing import PostDraft, PublishingAccountReference, PublishingPlatform


@dataclass(frozen=True)
class PublishingAccountReadiness:
    account: PublishingAccountReference
    is_connected: bool
    is_active: bool

    def __post_init__(self):
        if not isinstance(self.account, PublishingAccountReference):
            raise TypeError("Publishing account readiness requires an account reference.")
        if not isinstance(self.is_connected, bool) or not isinstance(self.is_active, bool):
            raise TypeError("Publishing account readiness flags must be boolean.")


@dataclass(frozen=True)
class PublishingPreflightRequest:
    workspace_id: str
    publication_id: str
    draft: PostDraft
    accounts: tuple[PublishingAccountReadiness, ...]
    title: str = ""

    def __post_init__(self):
        if not isinstance(self.workspace_id, str) or not self.workspace_id.strip():
            raise ValueError("Workspace identifier is required.")
        if not isinstance(self.publication_id, str) or not self.publication_id.strip():
            raise ValueError("Publication identifier is required.")
        if not isinstance(self.draft, PostDraft):
            raise TypeError("Publishing preflight requires a post draft.")
        if not isinstance(self.accounts, (tuple, list)) or not all(isinstance(item, PublishingAccountReadiness) for item in self.accounts):
            raise TypeError("Publishing preflight accounts are invalid.")
        if not isinstance(self.title, str):
            raise TypeError("Publication title must be a string.")
        object.__setattr__(self, "accounts", tuple(self.accounts))
        object.__setattr__(self, "title", self.title.strip())


@dataclass(frozen=True)
class PublishingPreflightIssue:
    code: str
    message: str


@dataclass(frozen=True)
class PublishingPreflightResult:
    issues: tuple[PublishingPreflightIssue, ...] = ()

    @property
    def is_ready(self):
        return not self.issues


class PublishingPreflightService:
    """Validates local publication readiness without adapters or credentials."""

    def __init__(self, *, workspace_id, supported_extensions, queue, workspace_exists=lambda _value: True):
        if not isinstance(workspace_id, str) or not workspace_id.strip():
            raise ValueError("Publishing workspace identifier is required.")
        extensions = tuple(sorted({str(value).lower() for value in supported_extensions}))
        if not extensions or any(not value.startswith(".") for value in extensions):
            raise ValueError("Supported video extensions are required.")
        self.workspace_id = workspace_id
        self.supported_extensions = extensions
        self.queue = queue
        self.workspace_exists = workspace_exists

    def validate(self, request: PublishingPreflightRequest) -> PublishingPreflightResult:
        issues = []
        if request.workspace_id != self.workspace_id or not self.workspace_exists(request.workspace_id):
            issues.append(PublishingPreflightIssue("workspace_unavailable", "The selected workspace is unavailable."))
        path = request.draft.media.local_path
        if not path.is_file():
            issues.append(PublishingPreflightIssue("media_unavailable", "The selected media file is unavailable."))
        elif path.suffix.lower() not in self.supported_extensions:
            issues.append(PublishingPreflightIssue("media_unsupported", "The selected media type is unsupported."))
        issues.extend(self._metadata_issues(request))
        issues.extend(self._account_issues(request))
        if not issues and self.queue.repository.find_identity(request.workspace_id, request.publication_id) is not None:
            issues.append(PublishingPreflightIssue("duplicate_publication", "This publication is already queued."))
        return PublishingPreflightResult(tuple(issues))

    @staticmethod
    def account_readiness(account, connection_readiness) -> PublishingAccountReadiness:
        """Adapt the secret-free S7.4 result for this local policy boundary."""
        return PublishingAccountReadiness(account, connection_readiness.is_ready, connection_readiness.state.value == "connected")

    @staticmethod
    def _metadata_issues(request):
        issues = []
        platforms = request.draft.platforms.values
        caption = request.draft.caption.text.strip()
        if PublishingPlatform.YOUTUBE in platforms and (not request.title or len(request.title) > 100):
            issues.append(PublishingPreflightIssue("youtube_title", "YouTube requires a title of 1 to 100 characters."))
        if PublishingPlatform.FACEBOOK in platforms and not (request.title or caption):
            issues.append(PublishingPreflightIssue("facebook_metadata", "Facebook requires a title or caption."))
        if PublishingPlatform.INSTAGRAM in platforms and (not caption or len(caption) > 2200):
            issues.append(PublishingPreflightIssue("instagram_caption", "Instagram requires a caption of 1 to 2200 characters."))
        if PublishingPlatform.TIKTOK in platforms and len(caption) > 2200:
            issues.append(PublishingPreflightIssue("tiktok_caption", "TikTok captions must be 2200 characters or fewer."))
        return issues

    @staticmethod
    def _account_issues(request):
        issues = []
        by_platform = {item.account.platform: item for item in request.accounts}
        for platform in request.draft.platforms.values:
            readiness = by_platform.get(platform)
            if readiness is None:
                issues.append(PublishingPreflightIssue(f"{platform.value}_account", f"A ready {platform.value} account is required."))
            elif not readiness.is_connected or not readiness.is_active:
                issues.append(PublishingPreflightIssue(f"{platform.value}_account", f"The selected {platform.value} account is not ready."))
        return issues
