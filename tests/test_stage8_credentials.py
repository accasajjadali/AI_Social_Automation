import sys
import pytest

from app.application.credential_consent import CredentialConsentController
from app.application.release_governance import ReleaseGovernanceConfiguration, ReleaseGovernancePolicy
from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.security.publishing_credentials import (
    CredentialAvailability, CredentialError, CredentialMaterial, CredentialReference,
    WindowsCredentialManagerProvider,
)


def reference():
    account = PublishingAccountReference("account-1", PublishingPlatform.YOUTUBE)
    return CredentialReference("credential-1", account)


class Backend:
    def __init__(self): self.values = {}
    def read(self, target): return self.values.get(target)
    def write(self, target, value): self.values[target] = value
    def delete(self, target): return self.values.pop(target, None) is not None


def test_windows_store_fails_closed_when_unavailable_and_never_exposes_material(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    provider = WindowsCredentialManagerProvider(Backend())
    assert provider.availability(reference()).availability is CredentialAvailability.UNAVAILABLE
    with pytest.raises(CredentialError) as error: provider.store(reference(), CredentialMaterial("test-only-secret"))
    assert "test-only-secret" not in str(error.value)


def test_windows_store_uses_only_opaque_manager_bytes_and_supports_reconnect_disconnect(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    backend = Backend(); provider = WindowsCredentialManagerProvider(backend)
    provider.store(reference(), CredentialMaterial("test-only-secret"))
    assert provider.availability(reference()).is_available
    assert provider.retrieve(reference()).material.reveal() == "test-only-secret"
    assert "test-only-secret" not in repr(provider.retrieve(reference()))
    assert provider.remove(reference()) and provider.availability(reference()).availability is CredentialAvailability.MISSING


def test_expired_or_revoked_store_failures_are_safe_readiness_states(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    class Broken(Backend):
        def read(self, _): raise OSError("Authorization: Bearer private-value")
    result = WindowsCredentialManagerProvider(Broken()).retrieve(reference())
    assert result.availability is CredentialAvailability.KEY_UNAVAILABLE
    assert "private-value" not in repr(result)


def test_consent_is_explicit_cancellable_and_never_activates_remote_publishing():
    consent = CredentialConsentController()
    assert not consent.state.accepted
    assert consent.cancel().accepted is False
    state = consent.accept()
    assert state.accepted and "does not enable publishing" in state.message
    assert not ReleaseGovernancePolicy().evaluate(ReleaseGovernanceConfiguration()).remote_publishing_active
