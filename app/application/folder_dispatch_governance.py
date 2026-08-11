"""Governed Folder-to-Publish transport activation.

This module never submits media.  It binds the existing fail-closed activation
service to one exact mapping and one verified derived output so later platform
adapters cannot accidentally use a different account, credential, or file.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from app.domain.publishing import PublishingPlatform


_SAFE_OUTPUT_STATES = frozenset({"completed", "ready", "rendered"})
_UNSAFE_REFERENCE_MARKERS = ("bearer ", "access_token", "refresh_token", "password=", "secret=")


@dataclass(frozen=True)
class FolderDispatchIntent:
    workspace_id: str
    mapping_id: str
    source_file_id: str
    derived_output_id: str
    derived_output_hash: str
    account_id: str
    destination_identity: str
    platform: PublishingPlatform
    credential_reference: str
    user_confirmed: bool

    def __post_init__(self) -> None:
        for name in (
            "workspace_id",
            "mapping_id",
            "source_file_id",
            "derived_output_id",
            "derived_output_hash",
            "account_id",
            "destination_identity",
            "credential_reference",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} is required.")
            object.__setattr__(self, name, value.strip())
        object.__setattr__(self, "platform", PublishingPlatform.parse(self.platform))
        if not isinstance(self.user_confirmed, bool):
            raise TypeError("user_confirmed must be boolean.")
        lowered = self.credential_reference.casefold()
        if any(marker in lowered for marker in _UNSAFE_REFERENCE_MARKERS):
            raise ValueError("Credential material cannot be used as a reference.")


@dataclass(frozen=True)
class FolderDispatchIssue:
    code: str
    message: str


@dataclass(frozen=True)
class FolderDispatchDecision:
    issues: tuple[FolderDispatchIssue, ...] = ()

    @property
    def is_ready(self) -> bool:
        return not self.issues


class FolderDispatchGovernance:
    """Exact-account activation and dispatch checks with no implicit enablement."""

    def __init__(
        self,
        *,
        routing,
        activation,
        account_approved: Callable[[object], bool],
        credential_ready: Callable[[str, object], bool],
        transport_ready: Callable[[PublishingPlatform, object], bool],
    ) -> None:
        self._routing = routing
        self._activation = activation
        self._account_approved = account_approved
        self._credential_ready = credential_ready
        self._transport_ready = transport_ready

    def evaluate_readiness(self, intent: FolderDispatchIntent) -> FolderDispatchDecision:
        issues: list[FolderDispatchIssue] = []
        mapping = self._routing.get_mapping(intent.workspace_id, intent.mapping_id)
        if mapping is None:
            return FolderDispatchDecision((FolderDispatchIssue("mapping_unavailable", "The folder mapping is unavailable."),))
        if not mapping.enabled:
            issues.append(FolderDispatchIssue("mapping_paused", "The folder mapping is paused."))
        if (
            mapping.account_id != intent.account_id
            or mapping.destination_identity != intent.destination_identity
            or mapping.platform is not intent.platform
        ):
            issues.append(FolderDispatchIssue("mapping_identity_mismatch", "The destination does not match the folder mapping."))

        source = next(
            (
                item
                for item in self._routing.list_source_files(intent.workspace_id, intent.mapping_id)
                if item.id == intent.source_file_id
            ),
            None,
        )
        if source is None:
            issues.append(FolderDispatchIssue("source_unavailable", "The mapped source video is unavailable."))

        output = next(
            (
                item
                for item in self._routing.list_outputs(intent.workspace_id, intent.mapping_id)
                if item.id == intent.derived_output_id
            ),
            None,
        )
        if output is None:
            issues.append(FolderDispatchIssue("output_unavailable", "The approved derived output is unavailable."))
        elif (
            output.source_file_id != intent.source_file_id
            or output.output_hash != intent.derived_output_hash
            or output.state.casefold() not in _SAFE_OUTPUT_STATES
        ):
            issues.append(FolderDispatchIssue("output_ineligible", "The derived output is not eligible for dispatch."))
        elif not Path(output.output_path).is_file():
            issues.append(FolderDispatchIssue("output_missing", "The derived output file is unavailable."))

        if not self._safe_check(self._account_approved, mapping):
            issues.append(FolderDispatchIssue("account_unapproved", "The destination account is not approved."))
        if not self._safe_check(self._credential_ready, intent.credential_reference, mapping):
            issues.append(FolderDispatchIssue("credential_unavailable", "The account credential is unavailable."))
        if not self._safe_check(self._transport_ready, intent.platform, mapping):
            issues.append(FolderDispatchIssue("transport_unavailable", "The platform transport is unavailable."))
        if not intent.user_confirmed:
            issues.append(FolderDispatchIssue("confirmation_required", "Confirm this exact account and output before activation."))
        return FolderDispatchDecision(tuple(issues))

    def activate(self, intent: FolderDispatchIntent, *, expires_at: datetime):
        """Activate only the existing controlled YouTube pilot after readiness."""

        decision = self.evaluate_readiness(intent)
        if not decision.is_ready:
            raise ValueError("Folder dispatch activation prerequisites are incomplete.")
        if intent.platform is not PublishingPlatform.YOUTUBE:
            raise ValueError("This platform does not have an approved activation flow.")
        return self._activation.activate_youtube_pilot(
            workspace_id=intent.workspace_id,
            account_id=intent.account_id,
            channel_id=intent.destination_identity,
            credential_ready=True,
            transport_ready=True,
            governance_ready=True,
            expires_at=expires_at,
        )

    def can_dispatch(self, intent: FolderDispatchIntent) -> FolderDispatchDecision:
        """Revalidate every condition and the persisted activation at dispatch."""

        decision = self.evaluate_readiness(intent)
        if not decision.is_ready:
            return decision
        active = self._activation.can_dispatch(
            workspace_id=intent.workspace_id,
            platform=intent.platform.value,
            account_id=intent.account_id,
            channel_id=intent.destination_identity,
        )
        if not active:
            return FolderDispatchDecision(
                (FolderDispatchIssue("activation_required", "Remote dispatch is disabled for this exact account."),)
            )
        return decision

    @staticmethod
    def _safe_check(action, *args) -> bool:
        try:
            result = action(*args)
        except Exception:
            return False
        return result is True
