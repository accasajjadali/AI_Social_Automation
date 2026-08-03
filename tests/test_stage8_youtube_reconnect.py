from datetime import datetime, timezone

import pytest

from app.application.credential_onboarding import CredentialOnboardingService
from app.application.youtube_reconnect import YouTubeOAuthReconnectService, YouTubeReconnectError
from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.security.publishing_credentials import CredentialAvailability, CredentialMaterial, CredentialReference, FakeCredentialProvider


class Accounts:
    def __init__(self, channel="channel-1"): self.item = type("Account", (), {"platform": "youtube", "channel_id": channel})(); self.updated = []
    def get(self, workspace, account): return self.item if (workspace, account) == ("workspace", "account") else None
    def update(self, workspace, account, **values): self.updated.append((workspace, account, values)); return self.item


class Connections:
    def __init__(self): self.values = {}
    def get(self, workspace, account): return self.values.get((workspace, account))
    def save(self, **values):
        item = type("Connection", (), values)(); self.values[(values["workspace_id"], values["account_id"])] = item; return item


class Flow:
    def __init__(self): self.browser = False
    def run_local_server(self, *, port, open_browser): self.browser = open_browser; return type("Credentials", (), {"to_json": lambda self: '{\"opaque\":\"value\"}'})()


def service(tmp_path, *, expected_channel="channel-1", returned_channel=None):
    client = tmp_path / "desktop-client.json"; client.write_text("{}", encoding="utf-8")
    provider, accounts, connections, flow = FakeCredentialProvider(), Accounts(expected_channel), Connections(), Flow()
    onboarding = CredentialOnboardingService(workspace_id="workspace", repository=connections, credentials=provider)
    reconnect = YouTubeOAuthReconnectService(workspace_id="workspace", onboarding=onboarding, accounts=accounts,
        scopes=["scope"], callback_port=8765, flow_factory=lambda *_: flow,
        channel_resolver=lambda _: returned_channel or expected_channel,
        now=lambda: datetime(2026, 1, 1, tzinfo=timezone.utc))
    return reconnect, provider, accounts, flow, client


def test_user_directed_reconnect_uses_browser_and_stores_only_opaque_windows_boundary_material(tmp_path):
    reconnect, provider, accounts, flow, client = service(tmp_path)
    account = PublishingAccountReference("account", PublishingPlatform.YOUTUBE)
    reconnect.reconnect(account, "reference", client)
    reference = CredentialReference("reference", account)
    assert flow.browser and provider.availability(reference).availability is CredentialAvailability.AVAILABLE
    assert accounts.updated[0][2]["status"] == "connected"
    assert "opaque" not in repr(reconnect)


def test_channel_mismatch_does_not_store_credential_or_update_account(tmp_path):
    reconnect, provider, accounts, _flow, client = service(tmp_path, returned_channel="unexpected")
    account = PublishingAccountReference("account", PublishingPlatform.YOUTUBE)
    with pytest.raises(YouTubeReconnectError, match="does not match"):
        reconnect.reconnect(account, "reference", client)
    assert provider.availability(CredentialReference("reference", account)).availability is CredentialAvailability.MISSING
    assert not accounts.updated
