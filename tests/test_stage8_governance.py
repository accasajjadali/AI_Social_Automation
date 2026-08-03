from dataclasses import fields
from pathlib import Path

import pytest

from app.application.release_governance import (
    GovernanceOwners,
    GovernanceDecision,
    PilotApprovals,
    ReleaseChannel,
    ReleaseGovernanceConfiguration,
    ReleaseGovernancePolicy,
    RemotePublishingMode,
)
from app.domain.publishing import PublishingPlatform


ROOT = Path(__file__).parents[1]


def test_governance_defaults_fail_closed_for_remote_publishing():
    decision = ReleaseGovernancePolicy().evaluate(ReleaseGovernanceConfiguration())

    assert decision.channel is ReleaseChannel.INTERNAL
    assert not decision.remote_publishing_active
    assert not decision.may_configure_pilot
    assert not decision.requires_first_publish_confirmation
    assert decision.issues == ()


def test_incomplete_pilot_approval_is_deterministically_disabled():
    configuration = ReleaseGovernanceConfiguration(
        channel=ReleaseChannel.CONTROLLED_PILOT,
        remote_publishing_mode=RemotePublishingMode.CONTROLLED_YOUTUBE_PILOT,
        pilot_platform=PublishingPlatform.YOUTUBE,
    )

    decision = ReleaseGovernancePolicy().evaluate(configuration)

    assert not decision.remote_publishing_active
    assert not decision.may_configure_pilot
    assert decision.issues == (
        "governance_owners_required",
        "release_approval_required",
        "security_approval_required",
        "credential_store_approval_required",
        "platform_approval_required",
        "test_account_approval_required",
    )


def test_only_a_fully_approved_youtube_pilot_can_be_configured():
    configuration = ReleaseGovernanceConfiguration(
        channel=ReleaseChannel.CONTROLLED_PILOT,
        remote_publishing_mode=RemotePublishingMode.CONTROLLED_YOUTUBE_PILOT,
        pilot_platform=PublishingPlatform.YOUTUBE,
        owners=GovernanceOwners("release-owner", "rollback-owner", "incident-owner"),
        approvals=PilotApprovals(True, True, True, True, True),
    )

    decision = ReleaseGovernancePolicy().evaluate(configuration)

    assert decision.may_configure_pilot
    assert decision.requires_first_publish_confirmation
    assert not decision.remote_publishing_active
    assert decision.issues == ()


def test_other_platform_or_wrong_channel_never_meets_pilot_gate():
    configuration = ReleaseGovernanceConfiguration(
        channel=ReleaseChannel.RELEASE_CANDIDATE,
        remote_publishing_mode=RemotePublishingMode.CONTROLLED_YOUTUBE_PILOT,
        pilot_platform=PublishingPlatform.INSTAGRAM,
        owners=GovernanceOwners("release", "rollback", "incident"),
        approvals=PilotApprovals(True, True, True, True, True),
    )

    decision = ReleaseGovernancePolicy().evaluate(configuration)

    assert decision.issues == ("pilot_channel_required", "youtube_pilot_only")
    assert not decision.may_configure_pilot


def test_governance_records_are_secret_free_and_owner_identifiers_reject_secret_markers():
    names = {field.name for model in (GovernanceOwners, PilotApprovals, ReleaseGovernanceConfiguration, GovernanceDecision) for field in fields(model)}
    assert not {"token", "password", "credential", "access_token", "refresh_token", "secret"} & names
    with pytest.raises(ValueError, match="secret material"):
        GovernanceOwners("release-token", "rollback", "incident")


def test_invalid_policy_inputs_are_rejected_without_coercion():
    with pytest.raises(TypeError, match="Release channel"):
        ReleaseGovernanceConfiguration(channel="internal")
    with pytest.raises(TypeError, match="Pilot approval"):
        PilotApprovals(release_approved="true")
    with pytest.raises(TypeError, match="configuration"):
        ReleaseGovernancePolicy().evaluate(object())


def test_governance_documentation_states_safe_defaults_and_external_gates():
    text = (ROOT / "docs" / "release-governance.md").read_text(encoding="utf-8").casefold()
    readme = (ROOT / "README.md").read_text(encoding="utf-8").casefold()

    for required in (
        "remote publishing is disabled by default",
        "private visibility by default",
        "no plaintext",
        "emergency kill switch",
        "clean-machine",
        "no repository workflow creates or stores signing keys",
    ):
        assert required in text
    assert "release governance" in readme
