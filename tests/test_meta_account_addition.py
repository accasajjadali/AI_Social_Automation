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


def test_add_meta_account_compatibility_alias_rejects_unsupported_platform():
    provider = FakeCredentialProvider()
    controller = AccountConnectionController((), availability=provider, removal=provider, adapters={}, create_account=lambda *_: None)
    state = controller.add_meta_account(PublishingPlatform.YOUTUBE, "Name", "123", None)
    assert not state.accounts and "facebook" in state.message.lower()


def test_add_social_account_accepts_tiktok_open_id_without_meta_numeric_rule():
    provider = FakeCredentialProvider(); created = []
    def create(platform, display_name, identifier, username):
        created.append((platform, display_name, identifier, username))
        account = PublishingAccountReference("tiktok-account", platform)
        return ConfiguredPublishingAccount(account, CredentialReference("desktop-tiktok", account), display_name, identifier)
    controller = AccountConnectionController((), availability=provider, removal=provider, adapters={}, create_account=create)
    state = controller.add_social_account(PublishingPlatform.TIKTOK, "TikTok Nature", "open-id_A1", "nature")
    assert created and state.accounts[0].external_identifier == "open-id_A1"


def test_add_social_account_allows_tiktok_identity_to_be_discovered_during_oauth():
    provider = FakeCredentialProvider(); created = []
    def create(platform, display_name, identifier, username):
        created.append((platform, display_name, identifier, username))
        account = PublishingAccountReference("pending-tiktok", platform)
        return ConfiguredPublishingAccount(account, CredentialReference("desktop-pending", account), display_name, "")
    controller = AccountConnectionController((), availability=provider, removal=provider, adapters={}, create_account=create)
    state = controller.add_social_account(PublishingPlatform.TIKTOK, "TikTok Nature", "", "nature")
    assert created and state.accounts[0].account.platform is PublishingPlatform.TIKTOK
