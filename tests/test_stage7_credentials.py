"""Deterministic S7.4 credential-onboarding coverage; no OS or network access."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from app.application.account_connections import AccountConnectionController, ConfiguredPublishingAccount
from app.application.credential_migration import LegacyCredentialMigrationService
from app.application.credential_onboarding import ConnectionState, CredentialOnboardingService
from app.database.models import SocialAccount
from app.database.session import create_database, create_session_factory
from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.repositories.publishing_connections import PublishingAccountConnectionRepository
from app.security.publishing_credentials import (
    CredentialAvailability, CredentialAvailabilityResult, CredentialError,
    CredentialMaterial, CredentialReference, FakeCredentialProvider,
    UnavailableCredentialProvider,
)


def account(): return PublishingAccountReference("account-1", PublishingPlatform.YOUTUBE)
def reference(): return CredentialReference("credential-1", account())


class Repository:
    def __init__(self): self.items = {}; self.fail = False
    def get(self, workspace_id, account_id): return self.items.get((workspace_id, account_id))
    def save(self, **values):
        if self.fail: raise OSError("private storage failure")
        item = type("Connection", (), values)()
        self.items[(values["workspace_id"], values["account_id"])] = item
        return item
    def remove(self, workspace_id, account_id):
        return self.items.pop((workspace_id, account_id), None) is not None


class StatusProvider(FakeCredentialProvider):
    def __init__(self, status): super().__init__(); self.status = status
    def availability(self, value): return CredentialAvailabilityResult(value, self.status)


def service(repo=None, provider=None):
    return CredentialOnboardingService(workspace_id="workspace", repository=repo or Repository(), credentials=provider or FakeCredentialProvider())


def test_unavailable_store_never_persists_or_reveals_credential_material():
    provider = UnavailableCredentialProvider()
    assert provider.availability(reference()).availability is CredentialAvailability.UNAVAILABLE
    with pytest.raises(CredentialError) as error:
        provider.store(reference(), CredentialMaterial("test-only-secret"))
    assert "test-only-secret" not in str(error.value)
    assert provider.remove(reference()) is False


def test_configuration_connection_rotation_and_disconnect_are_durable_and_idempotent():
    repository, provider = Repository(), FakeCredentialProvider(); onboarding = service(repository, provider)
    configured = onboarding.configure(account(), "credential-1")
    assert configured.state == "configured"
    first = onboarding.connect(account(), "credential-1", CredentialMaterial("test-only-secret"))
    second = onboarding.connect(account(), "credential-1", CredentialMaterial("replacement-secret"))
    assert first.state == second.state == "connected"
    assert provider.retrieve(reference()).material.reveal() == "replacement-secret"
    disconnected = onboarding.disconnect(account(), "credential-1")
    assert disconnected.state == "disconnected" and not provider.availability(reference()).is_available
    assert onboarding.disconnect(account(), "credential-1") is disconnected


def test_forget_cleans_secret_and_reference_without_claiming_remote_revocation():
    repository, provider = Repository(), FakeCredentialProvider(); onboarding = service(repository, provider)
    onboarding.connect(account(), "credential-1", CredentialMaterial("test-only-secret"))
    assert onboarding.forget(account(), "credential-1")
    assert repository.get("workspace", "account-1") is None
    assert provider.availability(reference()).availability is CredentialAvailability.MISSING


def test_storage_failure_does_not_create_metadata_and_persistence_failure_restores_secret_snapshot():
    repository, provider = Repository(), FakeCredentialProvider(); onboarding = service(repository, provider)
    provider.store(reference(), CredentialMaterial("old-secret")); repository.fail = True
    with pytest.raises(OSError): onboarding.connect(account(), "credential-1", CredentialMaterial("new-secret"))
    assert provider.retrieve(reference()).material.reveal() == "old-secret"
    assert repository.get("workspace", "account-1") is None


@pytest.mark.parametrize(
    ("availability", "state", "ready", "message"),
    [
        (CredentialAvailability.MISSING, ConnectionState.CONFIGURED, False, "not connected"),
        (CredentialAvailability.CORRUPT, ConnectionState.INVALID, False, "needs reconnection"),
        (CredentialAvailability.KEY_UNAVAILABLE, ConnectionState.INVALID, False, "needs reconnection"),
        (CredentialAvailability.UNAVAILABLE, ConnectionState.CONFIGURED, False, "storage is unavailable"),
    ],
)
def test_recovery_maps_unreadable_and_unavailable_states_to_safe_readiness(availability, state, ready, message):
    result = service(provider=StatusProvider(availability)).recover(account(), "credential-1")
    assert result.state is state and result.is_ready is ready and not result.is_remotely_validated and message in result.message.casefold()


def test_legacy_migration_is_explicit_non_destructive_and_requires_reconnect():
    legacy = type("Legacy", (), {"get": lambda self, account_id: object()})()
    plan = LegacyCredentialMigrationService(legacy).plan("account-1")
    assert plan.legacy_record_exists and plan.action == "reconnect_required"
    assert "not changed" in plan.message


def test_secret_free_connection_repository_persists_reference_state_only(tmp_path):
    url = f"sqlite:///{tmp_path / 'connections.sqlite3'}"; create_database(url); sessions = create_session_factory(url)
    with sessions() as session:
        session.add(SocialAccount(id="account-1", workspace_id="workspace", platform="youtube", account_name="Account", display_name="Account", account_identifier="account", status="configured", connection_status="configured", is_active=True))
        session.commit()
    repository = PublishingAccountConnectionRepository(sessions)
    stored = repository.save(workspace_id="workspace", account_id="account-1", platform="youtube", credential_id="credential-1", state="configured")
    loaded = repository.get("workspace", "account-1")
    assert stored.account_id == loaded.account_id == "account-1"
    assert loaded.credential_id == "credential-1" and loaded.state == "configured"
    assert not {"secret", "token", "material", "encrypted_credentials"} & set(loaded.__table__.columns.keys())
    assert loaded.__table__.foreign_keys


def test_account_controller_and_widget_render_only_safe_connection_state():
    from app.gui.account_connections import AccountConnectionsPage
    configured = ConfiguredPublishingAccount(account(), reference())
    controller = AccountConnectionController((configured,), availability=UnavailableCredentialProvider(), removal=UnavailableCredentialProvider(), adapters={}, onboarding=service(provider=UnavailableCredentialProvider()))
    state = controller.refresh()
    assert state.accounts[0].state == "configured" and "secret" not in repr(state).casefold()
    application = QApplication.instance() or QApplication([])
    page = AccountConnectionsPage(controller)
    assert page.connect_button.isEnabled() is False
    assert "unavailable" in page.notice.text().casefold()
    page.close(); application.processEvents()


def test_preflight_can_adapt_secret_free_local_readiness_without_credentials(tmp_path):
    from app.application.publishing_policy import PublishingPreflightService
    readiness = service(provider=FakeCredentialProvider()).readiness(account(), "credential-1")
    preflight_readiness = PublishingPreflightService.account_readiness(account(), readiness)
    assert not preflight_readiness.is_connected and not preflight_readiness.is_active


def test_credential_storage_document_records_the_safe_unavailable_policy():
    text = open("docs/credential-storage.md", encoding="utf-8").read().casefold()
    assert "safe unavailable" in text and "plaintext" in text and "reconnect_required" in text
