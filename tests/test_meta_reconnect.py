from datetime import datetime, timezone
import json

import pytest

from app.application.credential_onboarding import CredentialOnboardingService
from app.application.meta_reconnect import MetaOAuthReconnectService, MetaReconnectError
from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.security.publishing_credentials import CredentialAvailability, CredentialReference, FakeCredentialProvider


class Accounts:
    def __init__(self, platform, identifier):
        self.item = type("Account", (), {"platform": platform, "account_identifier": identifier})()
        self.updated = []
    def get(self, workspace, account):
        return self.item if (workspace, account) == ("workspace", "account") else None
    def update(self, workspace, account, **values):
        self.updated.append((workspace, account, values)); return self.item


class Connections:
    def __init__(self): self.values = {}
    def get(self, workspace, account): return self.values.get((workspace, account))
    def save(self, **values):
        item = type("Connection", (), values)(); self.values[(values["workspace_id"], values["account_id"])] = item; return item


class Runner:
    redirect_uri = "http://localhost:8766/meta-oauth/callback"
    def __init__(self): self.calls = []
    def authorize(self, configuration, scopes, state):
        self.calls.append((configuration, scopes, state)); return "authorization-code"


class Client:
    def __init__(self, pages): self.pages = pages; self.exchanges = []
    def exchange_code(self, configuration, code, redirect_uri): return "user-token"
    def exchange_long_lived_token(self, configuration, token):
        self.exchanges.append((configuration.app_id, token)); return "long-lived-user-token"
    def list_pages(self, token): assert token == "long-lived-user-token"; return self.pages


def service(platform, identifier, pages):
    provider, accounts, connections, runner = FakeCredentialProvider(), Accounts(platform, identifier), Connections(), Runner()
    onboarding = CredentialOnboardingService(workspace_id="workspace", repository=connections, credentials=provider)
    reconnect = MetaOAuthReconnectService(workspace_id="workspace", onboarding=onboarding, accounts=accounts,
        oauth_client=Client(pages), authorization_runner=runner,
        now=lambda: datetime(2026, 8, 15, tzinfo=timezone.utc))
    return reconnect, provider, accounts, runner


def configuration():
    return json.dumps({"app_id": "app-id", "app_secret": "never-log-this", "configuration_id": "config-id"})


def test_facebook_reconnect_matches_exact_page_and_stores_page_token_only_in_opaque_boundary():
    pages = ({"id": "page-1", "name": "Page", "access_token": "page-token",
              "instagram_business_account": {"id": "ig-1", "username": "artist"}},)
    reconnect, provider, accounts, runner = service("facebook", "page-1", pages)
    account = PublishingAccountReference("account", PublishingPlatform.FACEBOOK)
    reconnect.reconnect(account, "reference", configuration())
    result = provider.retrieve(CredentialReference("reference", account))
    assert result.availability is CredentialAvailability.AVAILABLE
    material = json.loads(result.material.reveal())
    assert material["page_id"] == "page-1" and material["page_access_token"] == "page-token"
    assert "never-log-this" not in result.material.reveal()
    assert accounts.updated[0][2]["status"] == "connected" and runner.calls


def test_instagram_reconnect_matches_exact_linked_professional_account():
    pages = ({"id": "page-1", "access_token": "page-token",
              "instagram_business_account": {"id": "ig-1", "username": "artist"}},)
    reconnect, provider, _accounts, _runner = service("instagram", "ig-1", pages)
    account = PublishingAccountReference("account", PublishingPlatform.INSTAGRAM)
    reconnect.reconnect(account, "reference", configuration())
    material = json.loads(provider.retrieve(CredentialReference("reference", account)).material.reveal())
    assert material["instagram_user_id"] == "ig-1" and material["access_token"] == "page-token"


def test_account_mismatch_does_not_store_or_update():
    pages = ({"id": "different-page", "access_token": "page-token"},)
    reconnect, provider, accounts, _runner = service("facebook", "page-1", pages)
    account = PublishingAccountReference("account", PublishingPlatform.FACEBOOK)
    with pytest.raises(MetaReconnectError, match="does not match"):
        reconnect.reconnect(account, "reference", configuration())
    assert provider.availability(CredentialReference("reference", account)).availability is CredentialAvailability.MISSING
    assert not accounts.updated


def test_configuration_repr_never_exposes_app_secret():
    from app.application.meta_reconnect import MetaOAuthConfiguration
    parsed = MetaOAuthConfiguration.from_json(configuration())
    assert "never-log-this" not in repr(parsed)
