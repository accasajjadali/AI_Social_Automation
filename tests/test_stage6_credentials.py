import pytest

from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.security.publishing_credentials import (
    CredentialAvailability,
    CredentialError,
    CredentialMaterial,
    CredentialReference,
    CredentialRetrievalResult,
    FakeCredentialProvider,
)


def _reference():
    return CredentialReference("credential-1", PublishingAccountReference("account-1", PublishingPlatform.YOUTUBE))


def test_credential_reference_round_trips_without_secret_fields():
    reference = _reference()
    assert CredentialReference.from_dict(reference.to_dict()) == reference
    assert set(reference.to_dict()) == {"credential_id", "account"}
    assert not {"token", "secret", "password", "oauth", "refresh"} & set(repr(reference).casefold().split())


@pytest.mark.parametrize("identifier", ("", " ", None, 1))
def test_credential_reference_rejects_invalid_identity(identifier):
    with pytest.raises(CredentialError):
        CredentialReference(identifier, PublishingAccountReference("account", PublishingPlatform.FACEBOOK))


@pytest.mark.parametrize("value", ({}, {"credential_id": "c"}, {"credential_id": "c", "account": {}, "extra": "x"}))
def test_credential_reference_rejects_malformed_mapping(value):
    with pytest.raises(CredentialError):
        CredentialReference.from_dict(value)


def test_fake_credential_provider_reports_availability_retrieves_and_removes_without_leaking_material():
    provider = FakeCredentialProvider(); reference = _reference(); material = CredentialMaterial("test-only-value")
    assert provider.availability(reference).availability is CredentialAvailability.MISSING
    missing = provider.retrieve(reference)
    assert missing.material is None and missing.error_code == "credential_missing"
    provider.store(reference, material)
    retrieved = provider.retrieve(reference)
    assert retrieved.availability is CredentialAvailability.AVAILABLE and retrieved.material is material
    assert "test-only-value" not in repr(material) and "test-only-value" not in str(material) and "test-only-value" not in repr(retrieved)
    assert provider.remove(reference) and not provider.remove(reference)


def test_credential_results_reject_material_leakage_combinations():
    reference = _reference()
    with pytest.raises(CredentialError):
        CredentialRetrievalResult(reference, CredentialAvailability.AVAILABLE)
    with pytest.raises(CredentialError):
        CredentialRetrievalResult(reference, CredentialAvailability.MISSING, CredentialMaterial("test-only-value"))


def test_credential_module_has_no_qt_network_or_eager_credential_store_dependency():
    source = __import__("app.security.publishing_credentials", fromlist=["__file__"]).__file__
    text = open(source, encoding="utf-8").read().lower()
    assert "import pyside" not in text and "import requests" not in text and "keyring" not in text
    assert "windowscredentialmanagerprovider" in text and "import ctypes" in text
    assert "from ctypes import wintypes" in text  # lazy inside the native backend constructor
