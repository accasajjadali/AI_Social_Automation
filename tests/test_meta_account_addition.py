from app.application.account_connections import AccountConnectionController, ConfiguredPublishingAccount
from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.security.publishing_credentials import CredentialReference, FakeCredentialProvider


def test_add_meta_account_uses_exact_external_id_and_refreshes_connection_rows():
    provider = FakeCredentialProvider()
    created = []
    def create(platform, display_name, identifier, username):
        created.append((platform, display_name, identifier, username))
        account = PublishingAccountReference("new-account", platform)
        return ConfiguredPublishingAccount(account, CredentialReference("desktop-new-account", account), display_name, identifier)
    controller = AccountConnectionController((), availability=provider, removal=provider, adapters={}, create_account=create)
    state = controller.add_meta_account(PublishingPlatform.FACEBOOK, "Nature Art", "123456789", None)
    assert created == [(PublishingPlatform.FACEBOOK, "Nature Art", "123456789", None)]
    assert len(state.accounts) == 1
    assert state.accounts[0].display_name == "Nature Art"
    assert state.accounts[0].external_identifier == "123456789"


def test_add_meta_account_rejects_missing_exact_identifier_without_creation():
    provider = FakeCredentialProvider(); created = []
    controller = AccountConnectionController((), availability=provider, removal=provider, adapters={},
        create_account=lambda *values: created.append(values))
    state = controller.add_meta_account(PublishingPlatform.INSTAGRAM, "Nature Art", "", "artist")
    assert not created and not state.accounts
    assert "required" in state.message.lower()


def test_add_meta_account_rejects_unsupported_platform():
    provider = FakeCredentialProvider()
    controller = AccountConnectionController((), availability=provider, removal=provider, adapters={}, create_account=lambda *_: None)
    state = controller.add_meta_account(PublishingPlatform.TIKTOK, "Name", "123", None)
    assert not state.accounts and "facebook or instagram" in state.message.lower()
