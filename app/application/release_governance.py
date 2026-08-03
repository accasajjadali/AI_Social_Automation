"""Deterministic, secret-free release and remote-publishing governance.

This module records whether a future controlled pilot has its required
approvals.  It never starts publishing, resolves credentials, or performs I/O.
Desktop composition remains offline until a later, explicitly approved stage
owns an actual dispatch integration.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from app.domain.publishing import PublishingPlatform


class ReleaseChannel(str, Enum):
    INTERNAL = "internal"
    CONTROLLED_PILOT = "controlled_pilot"
    RELEASE_CANDIDATE = "release_candidate"
    PUBLIC = "public"


class RemotePublishingMode(str, Enum):
    DISABLED = "disabled"
    CONTROLLED_YOUTUBE_PILOT = "controlled_youtube_pilot"


@dataclass(frozen=True)
class GovernanceOwners:
    """Stable, non-secret role identifiers for a release decision."""

    release: str
    rollback: str
    incident: str

    def __post_init__(self) -> None:
        for value in (self.release, self.rollback, self.incident):
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > 80:
                raise ValueError("Governance owner identifiers are required.")
            if any(marker in value.casefold() for marker in ("token", "secret", "password", "apikey")):
                raise ValueError("Governance owner identifiers must not contain secret material.")


@dataclass(frozen=True)
class PilotApprovals:
    """Boolean evidence gates; no credential or OAuth data belongs here."""

    release_approved: bool = False
    security_approved: bool = False
    credential_store_approved: bool = False
    platform_approved: bool = False
    test_account_approved: bool = False

    def __post_init__(self) -> None:
        if not all(isinstance(value, bool) for value in (
            self.release_approved,
            self.security_approved,
            self.credential_store_approved,
            self.platform_approved,
            self.test_account_approved,
        )):
            raise TypeError("Pilot approval values must be boolean.")

    @property
    def is_complete(self) -> bool:
        return all((
            self.release_approved,
            self.security_approved,
            self.credential_store_approved,
            self.platform_approved,
            self.test_account_approved,
        ))


@dataclass(frozen=True)
class ReleaseGovernanceConfiguration:
    """Future enablement input with a secure disabled-by-default policy."""

    channel: ReleaseChannel = ReleaseChannel.INTERNAL
    remote_publishing_mode: RemotePublishingMode = RemotePublishingMode.DISABLED
    pilot_platform: PublishingPlatform | None = None
    owners: GovernanceOwners | None = None
    approvals: PilotApprovals = PilotApprovals()

    def __post_init__(self) -> None:
        if not isinstance(self.channel, ReleaseChannel):
            raise TypeError("Release channel is invalid.")
        if not isinstance(self.remote_publishing_mode, RemotePublishingMode):
            raise TypeError("Remote publishing mode is invalid.")
        if self.pilot_platform is not None and not isinstance(self.pilot_platform, PublishingPlatform):
            raise TypeError("Pilot platform is invalid.")
        if self.owners is not None and not isinstance(self.owners, GovernanceOwners):
            raise TypeError("Governance owners are invalid.")
        if not isinstance(self.approvals, PilotApprovals):
            raise TypeError("Pilot approvals are invalid.")


@dataclass(frozen=True)
class GovernanceDecision:
    channel: ReleaseChannel
    remote_publishing_active: bool
    may_configure_pilot: bool
    requires_first_publish_confirmation: bool
    issues: tuple[str, ...] = ()


class ReleaseGovernancePolicy:
    """Evaluate release gates without I/O or side effects."""

    def evaluate(self, configuration: ReleaseGovernanceConfiguration) -> GovernanceDecision:
        if not isinstance(configuration, ReleaseGovernanceConfiguration):
            raise TypeError("Release governance configuration is required.")

        issues: list[str] = []
        wants_pilot = configuration.remote_publishing_mode is RemotePublishingMode.CONTROLLED_YOUTUBE_PILOT
        if not wants_pilot:
            return GovernanceDecision(configuration.channel, False, False, False)

        if configuration.channel is not ReleaseChannel.CONTROLLED_PILOT:
            issues.append("pilot_channel_required")
        if configuration.pilot_platform is not PublishingPlatform.YOUTUBE:
            issues.append("youtube_pilot_only")
        if configuration.owners is None:
            issues.append("governance_owners_required")
        if not configuration.approvals.release_approved:
            issues.append("release_approval_required")
        if not configuration.approvals.security_approved:
            issues.append("security_approval_required")
        if not configuration.approvals.credential_store_approved:
            issues.append("credential_store_approval_required")
        if not configuration.approvals.platform_approved:
            issues.append("platform_approval_required")
        if not configuration.approvals.test_account_approved:
            issues.append("test_account_approval_required")

        # This policy is intentionally not a dispatch switch.  A later approved
        # integration may use ``may_configure_pilot`` plus a per-action user
        # confirmation, while normal desktop composition remains offline.
        return GovernanceDecision(
            configuration.channel,
            remote_publishing_active=False,
            may_configure_pilot=not issues,
            requires_first_publish_confirmation=not issues,
            issues=tuple(issues),
        )
