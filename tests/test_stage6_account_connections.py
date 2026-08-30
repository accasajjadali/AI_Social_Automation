import pytest

from app.application.account_connections import AccountConnectionController, ConfiguredPublishingAccount
from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.platforms.publishing_adapters import FakePublishingPlatformAdapter
from app.security.publishing_credentials import CredentialMaterial, CredentialReference, FakeCredentialProvider


def _configured():
    account = PublishingAccountReference("account-1", PublishingPlatform.YOUTUBE)
    return ConfiguredPublishingAccount(account, CredentialReference("credential-1", account))


def _controller(provider=None, requested=None):
    item = _configured(); provider = provider or FakeCredentialProvider()
    return AccountConnectionController((item,), availability=provider, removal=provider, adapters={PublishingPlatform.YOUTUBE: FakePublishingPlatformAdapter(PublishingPlatform.YOUTUBE)}, request_connect=(lambda account: requested.append(account)) if requested is not None else None), item, provider


def test_refresh_uses_secret_free_availability_and_adapter_validation():
    controller, item, provider = _controller()
    provider.store(item.credential, CredentialMaterial("opaque"))
    row = controller.refresh().accounts[0]
    assert row.account == item.account and row.is_connected and row.is_valid
    assert "opaque" not in repr(controller.state)


def test_connect_is_injected_request_only_without_credentials_or_browser():
    requested=[]; controller, item, _ = _controller(requested=requested)
    state=controller.request_connect(item.account.account_id)
    assert requested == [item.account] and state.message == "Connection request recorded."


def test_duplicate_connection_request_is_blocked_without_repeating_callback():
    requested=[]; controller, item, _ = _controller(requested=requested)
    controller.request_connect(item.account.account_id)
    state = controller.request_connect(item.account.account_id)
    assert requested == [item.account]
    assert "already pending" in state.message


def test_disconnect_removes_only_reference_and_refreshes():
    controller, item, provider = _controller(); provider.store(item.credential, CredentialMaterial("opaque"))
    assert controller.disconnect(item.account.account_id).accounts[0].is_connected is False
    assert controller.disconnect(item.account.account_id).accounts[0].is_connected is False


def test_refresh_failure_keeps_previous_truthful_rows_and_uses_one_friendly_error():
    class BrokenAvailability:
        def availability(self, reference): raise RuntimeError("unavailable")
    controller, item, provider = _controller(); provider.store(item.credential, CredentialMaterial("opaque"))
    prior = controller.refresh().accounts
    controller._availability = BrokenAvailability()
    first = controller.refresh(); second = controller.refresh()
    assert first.accounts == prior == second.accounts
    assert first.message == second.message and "Could not refresh accounts" in first.message


def test_disposal_is_idempotent_and_blocks_actions():
    controller, item, _ = _controller(); controller.dispose(); controller.dispose()
    assert controller.state.is_disposed
    assert "unavailable" in controller.request_connect(item.account.account_id).message.lower()


def test_malformed_configured_account_is_rejected():
    account=PublishingAccountReference("a", PublishingPlatform.YOUTUBE)
    with pytest.raises(ValueError, match="belong"):
        ConfiguredPublishingAccount(account, CredentialReference("c", PublishingAccountReference("other", PublishingPlatform.YOUTUBE)))


def test_refresh_recognizes_muapi_backed_tiktok_without_fake_oauth_credential():
    account = PublishingAccountReference("trend-pulse", PublishingPlatform.TIKTOK)
    configured = ConfiguredPublishingAccount(
        account,
        CredentialReference("desktop-trend-pulse", account),
        "Trend Pulse",
        "trend.pulse97",
        "muapi",
    )
    provider = FakeCredentialProvider()
    controller = AccountConnectionController(
        (configured,), availability=provider, removal=provider, adapters={}
    )

    row = controller.refresh().accounts[0]

    assert row.is_connected is True
    assert row.state == "connected via MuAPI"
    assert provider.availability(configured.credential).is_available is False
