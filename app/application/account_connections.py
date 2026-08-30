"""Qt-free account-connection presentation controller.

It coordinates only secret-free account references and credential availability.
Authentication, browser launch, and credential material deliberately stay outside
this controller.
"""
from dataclasses import dataclass
from typing import Callable, Mapping

from app.application.lifecycle import FriendlyErrorReporter
from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.platforms.publishing_adapters import PublishingPlatformAdapter
from app.security.publishing_credentials import (
    CredentialAvailabilityProvider,
    CredentialReference,
    CredentialRemovalProvider,
)


@dataclass(frozen=True)
class ConfiguredPublishingAccount:
    account: PublishingAccountReference
    credential: CredentialReference
    display_name: str = ""
    external_identifier: str = ""
    connection_provider: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.account, PublishingAccountReference) or not isinstance(self.credential, CredentialReference):
            raise ValueError("Configured account requires account and credential references.")
        if self.credential.account != self.account:
            raise ValueError("Credential reference must belong to the configured account.")


@dataclass(frozen=True)
class AccountConnectionItem:
    account: PublishingAccountReference
    is_connected: bool
    is_valid: bool
    state: str = "configured"
    message: str = ""
    display_name: str = ""
    external_identifier: str = ""


@dataclass(frozen=True)
class AccountConnectionsPresentationState:
    accounts: tuple[AccountConnectionItem, ...] = ()
    message: str = ""
    is_disposed: bool = False


class AccountConnectionController:
    """Injected Qt-free account availability, request, validation, and removal."""

    def __init__(
        self,
        accounts: tuple[ConfiguredPublishingAccount, ...],
        *,
        availability: CredentialAvailabilityProvider,
        removal: CredentialRemovalProvider,
        adapters: Mapping[object, PublishingPlatformAdapter],
        request_connect: Callable[[PublishingAccountReference], None] | None = None,
        reconnect: Callable[[PublishingAccountReference, str, str], None] | None = None,
        create_account: Callable[[PublishingPlatform, str, str, str | None], ConfiguredPublishingAccount] | None = None,
        onboarding=None,
        errors: FriendlyErrorReporter | None = None,
    ) -> None:
        if not all(isinstance(item, ConfiguredPublishingAccount) for item in accounts):
            raise ValueError("Configured publishing accounts are required.")
        ids = [item.account.account_id for item in accounts]
        if len(set(ids)) != len(ids):
            raise ValueError("Configured publishing account identifiers must be unique.")
        self._accounts = tuple(sorted(accounts, key=lambda item: item.account.account_id))
        self._availability, self._removal, self._adapters = availability, removal, dict(adapters)
        self._request_connect, self._reconnect, self._create_account = request_connect, reconnect, create_account
        self._onboarding, self._errors = onboarding, errors or FriendlyErrorReporter()
        self._requested_accounts: set[str] = set()
        self._state = AccountConnectionsPresentationState()
        self._disposed = False

    @property
    def state(self) -> AccountConnectionsPresentationState:
        return self._state

    @property
    def can_reconnect(self) -> bool:
        return self._reconnect is not None and not self._disposed

    @property
    def can_add_social(self) -> bool:
        return self._create_account is not None and not self._disposed

    @property
    def can_add_meta(self) -> bool:
        return self.can_add_social

    def refresh(self) -> AccountConnectionsPresentationState:
        if self._disposed:
            return self._state
        try:
            rows = []
            for configured in self._accounts:
                readiness = self._onboarding.readiness(configured.account, configured.credential.credential_id) if self._onboarding else None
                provider_connected = configured.connection_provider == "muapi"
                connected = provider_connected or (readiness.is_ready if readiness is not None else self._availability.availability(configured.credential).is_available)
                adapter = self._adapters.get(configured.account.platform)
                valid = bool(adapter and adapter.validate_account(configured.account).is_valid)
                rows.append(AccountConnectionItem(
                    configured.account, connected, valid,
                    "connected via MuAPI" if provider_connected else (readiness.state.value if readiness is not None else ("connected" if connected else "configured")),
                    "Publishing is connected through MuAPI." if provider_connected else (readiness.message if readiness is not None else ""),
                    configured.display_name, configured.external_identifier,
                ))
            self._state = AccountConnectionsPresentationState(tuple(rows))
        except Exception as error:
            self._state = AccountConnectionsPresentationState(self._state.accounts, self._errors.report("Could not refresh accounts", error).message)
        return self._state

    def request_connect(self, account_id: str) -> AccountConnectionsPresentationState:
        configured = self._find(account_id)
        if self._disposed or configured is None:
            return self._failure("Could not request account connection", "Account is unavailable.")
        if self._request_connect is None:
            return self._failure("Could not request account connection", "Connection requests are unavailable.")
        if configured.account.account_id in self._requested_accounts:
            return self._failure("Could not request account connection", "A connection request is already pending.")
        try:
            self._request_connect(configured.account)
            self._requested_accounts.add(configured.account.account_id)
            self._state = AccountConnectionsPresentationState(self._state.accounts, "Connection request recorded.")
        except Exception as error:
            self._state = AccountConnectionsPresentationState(self._state.accounts, self._errors.report("Could not request account connection", error).message)
        return self._state

    def add_social_account(self, platform, display_name: str, external_identifier: str, username: str | None = None) -> AccountConnectionsPresentationState:
        if self._disposed or self._create_account is None:
            return self._failure("Could not add social account", "Account creation is unavailable.")
        try:
            platform = PublishingPlatform.parse(platform)
        except Exception:
            return self._failure("Could not add social account", "Select Facebook, Instagram, or TikTok.")
        if platform not in {PublishingPlatform.FACEBOOK, PublishingPlatform.INSTAGRAM, PublishingPlatform.TIKTOK}:
            return self._failure("Could not add social account", "Select Facebook, Instagram, or TikTok.")
        if not isinstance(display_name, str) or not display_name.strip():
            return self._failure("Could not add social account", "Display name is required.")
        if not isinstance(external_identifier, str):
            return self._failure("Could not add social account", "The platform account ID must be text.")
        if platform in {PublishingPlatform.FACEBOOK, PublishingPlatform.INSTAGRAM} and not external_identifier.strip().isdigit():
            return self._failure("Could not add social account", "The exact numeric Meta account ID is required.")
        try:
            configured = self._create_account(platform, display_name.strip(), external_identifier.strip(), username)
            if not isinstance(configured, ConfiguredPublishingAccount):
                raise ValueError("Account creation did not return a configured account.")
            if self._find(configured.account.account_id) is not None:
                raise ValueError("Account is already configured.")
            self._accounts = tuple(sorted((*self._accounts, configured), key=lambda item: item.account.account_id))
            state = self.refresh()
            self._state = AccountConnectionsPresentationState(state.accounts, "Social account added. Connect it to continue.")
        except Exception as error:
            self._state = AccountConnectionsPresentationState(self._state.accounts, self._errors.report("Could not add social account", error).message)
        return self._state

    def add_meta_account(self, platform, display_name: str, external_identifier: str, username: str | None = None) -> AccountConnectionsPresentationState:
        return self.add_social_account(platform, display_name, external_identifier, username)

    def disconnect(self, account_id: str) -> AccountConnectionsPresentationState:
        configured = self._find(account_id)
        if self._disposed or configured is None:
            return self._failure("Could not disconnect account", "Account is unavailable.")
        try:
            if self._onboarding is not None:
                self._onboarding.disconnect(configured.account, configured.credential.credential_id)
            else:
                self._removal.remove(configured.credential)
            return self.refresh()
        except Exception as error:
            self._state = AccountConnectionsPresentationState(self._state.accounts, self._errors.report("Could not disconnect account", error).message)
            return self._state

    def reconnect(self, account_id: str, client_configuration: str) -> AccountConnectionsPresentationState:
        configured = self._find(account_id)
        if self._disposed or configured is None:
            return self._failure("Could not reconnect account", "Account is unavailable.")
        if self._reconnect is None:
            return self._failure("Could not reconnect account", "Account reconnect is unavailable.")
        try:
            self._reconnect(configured.account, configured.credential.credential_id, client_configuration)
            return self.refresh()
        except Exception as error:
            self._state = AccountConnectionsPresentationState(self._state.accounts, self._errors.report("Could not reconnect account", error).message)
            return self._state

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        self._requested_accounts.clear()
        self._state = AccountConnectionsPresentationState(self._state.accounts, self._state.message, True)

    def _find(self, account_id: object) -> ConfiguredPublishingAccount | None:
        return next((item for item in self._accounts if item.account.account_id == account_id), None)

    def _failure(self, context: str, message: str) -> AccountConnectionsPresentationState:
        self._state = AccountConnectionsPresentationState(self._state.accounts, self._errors.report(context, ValueError(message)).message, self._disposed)
        return self._state
