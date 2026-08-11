"""Offline, secret-safe account connection lifecycle coordination."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.domain.publishing import PublishingAccountReference
from app.security.publishing_credentials import (
    CredentialAvailability, CredentialMaterial, CredentialReference,
)


class ConnectionState(StrEnum):
    CONFIGURED = "configured"
    CONNECTED = "connected"
    INVALID = "invalid"
    DISCONNECTED = "disconnected"


@dataclass(frozen=True)
class ConnectionReadiness:
    account: PublishingAccountReference
    state: ConnectionState
    is_ready: bool
    message: str
    is_remotely_validated: bool = False


class CredentialOnboardingService:
    """Coordinates a secret store and durable secret-free account metadata.

    It has no OAuth, network validation, or Qt dependency.  `material` is an
    opaque boundary value and is never returned, persisted, logged, or placed
    in an error message.
    """

    def __init__(self, *, workspace_id: str, repository, credentials) -> None:
        if not isinstance(workspace_id, str) or not workspace_id.strip():
            raise ValueError("Workspace identifier is required.")
        self.workspace_id, self.repository, self.credentials = workspace_id, repository, credentials

    def configure(self, account: PublishingAccountReference, credential_id: str):
        reference = self._reference(account, credential_id)
        existing = self.repository.get(self.workspace_id, account.account_id)
        if existing is not None and existing.credential_id == reference.credential_id:
            return existing
        return self.repository.save(
            workspace_id=self.workspace_id, account_id=account.account_id,
            platform=account.platform.value, credential_id=reference.credential_id,
            state=ConnectionState.CONFIGURED.value,
        )

    def connect(self, account: PublishingAccountReference, credential_id: str, material: CredentialMaterial):
        reference = self._reference(account, credential_id)
        if not isinstance(material, CredentialMaterial):
            raise ValueError("Opaque credential material is required.")
        previous = self.repository.get(self.workspace_id, account.account_id)
        snapshot = self._snapshot(reference)
        try:
            self.credentials.store(reference, material)
            return self.repository.save(
                workspace_id=self.workspace_id, account_id=account.account_id,
                platform=account.platform.value, credential_id=reference.credential_id,
                state=ConnectionState.CONNECTED.value,
            )
        except Exception:
            self._restore(reference, snapshot)
            # Repository save is independently transactional.  If it failed it
            # retained `previous`; failures before it leave it untouched too.
            raise

    def disconnect(self, account: PublishingAccountReference, credential_id: str):
        reference = self._reference(account, credential_id)
        previous = self.repository.get(self.workspace_id, account.account_id)
        if previous is not None and previous.state == ConnectionState.DISCONNECTED.value:
            return previous
        snapshot = self._snapshot(reference)
        try:
            self.credentials.remove(reference)
            return self.repository.save(
                workspace_id=self.workspace_id, account_id=account.account_id,
                platform=account.platform.value, credential_id=reference.credential_id,
                state=ConnectionState.DISCONNECTED.value,
            )
        except Exception:
            self._restore(reference, snapshot)
            raise

    def forget(self, account: PublishingAccountReference, credential_id: str) -> bool:
        """Delete local secret material and secret-free metadata together.

        This is the account-removal hook for future account management.  It
        never asks a platform to revoke or delete a remote account.
        """
        reference = self._reference(account, credential_id)
        snapshot = self._snapshot(reference)
        try:
            self.credentials.remove(reference)
            return self.repository.remove(self.workspace_id, account.account_id)
        except Exception:
            self._restore(reference, snapshot)
            raise

    def recover(self, account: PublishingAccountReference, credential_id: str) -> ConnectionReadiness:
        reference = self._reference(account, credential_id)
        availability = self.credentials.availability(reference).availability
        if availability is CredentialAvailability.AVAILABLE:
            state, ready, message, code = ConnectionState.CONNECTED, True, "Credential is available locally.", None
        elif availability in {CredentialAvailability.CORRUPT, CredentialAvailability.KEY_UNAVAILABLE}:
            state, ready, message, code = ConnectionState.INVALID, False, "Credential needs reconnection.", "credential_unreadable"
        elif availability is CredentialAvailability.UNAVAILABLE:
            state, ready, message, code = ConnectionState.CONFIGURED, False, "Secure credential storage is unavailable.", "secure_store_unavailable"
        else:
            state, ready, message, code = ConnectionState.CONFIGURED, False, "Credential is not connected.", "credential_missing"
        self.repository.save(
            workspace_id=self.workspace_id, account_id=account.account_id,
            platform=account.platform.value, credential_id=reference.credential_id,
            state=state.value, safe_error_code=code,
        )
        return ConnectionReadiness(account, state, ready, message, False)

    def readiness(self, account: PublishingAccountReference, credential_id: str) -> ConnectionReadiness:
        return self.recover(account, credential_id)

    @staticmethod
    def _reference(account: PublishingAccountReference, credential_id: str) -> CredentialReference:
        if not isinstance(account, PublishingAccountReference):
            raise ValueError("Publishing account is required.")
        return CredentialReference(credential_id, account)

    def _snapshot(self, reference):
        provider = self.credentials
        return provider.snapshot(reference) if hasattr(provider, "snapshot") else None

    def _restore(self, reference, snapshot) -> None:
        provider = self.credentials
        if hasattr(provider, "restore"):
            provider.restore(reference, snapshot)
        elif snapshot is None:
            provider.remove(reference)
