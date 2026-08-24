import json
from app.application.tiktok_reconnect import TikTokOAuthConfiguration, TikTokOAuthReconnectService, TikTokReconnectError
from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.security.publishing_credentials import CredentialReference, FakeCredentialProvider
from app.application.credential_onboarding import CredentialOnboardingService


class Accounts:
    def __init__(self, identifier): self.item=type("Account",(),{"platform":"tiktok","account_identifier":identifier})(); self.updated=[]
    def get(self,w,a): return self.item
    def update(self,w,a,**values): self.updated.append(values); return self.item
class Connections:
    def __init__(self): self.values={}
    def get(self,w,a): return self.values.get((w,a))
    def save(self,**v): item=type("Connection",(),v)(); self.values[(v["workspace_id"],v["account_id"])]=item; return item
class Runner:
    redirect_uri="http://localhost:8767/tiktok-oauth/callback/"
    def authorize(self,configuration,state): return "code","verifier"
class Client:
    def __init__(self,open_id): self.open_id=open_id
    def exchange_code(self,*_): return {"access_token":"token","refresh_token":"refresh","open_id":self.open_id,"scope":"video.publish,video.upload"}


def build(expected,returned):
    provider=FakeCredentialProvider(); accounts=Accounts(expected); onboarding=CredentialOnboardingService(workspace_id="w",repository=Connections(),credentials=provider)
    return TikTokOAuthReconnectService(workspace_id="w",onboarding=onboarding,accounts=accounts,oauth_client=Client(returned),authorization_runner=Runner()),provider,accounts


def config(): return json.dumps({"client_key":"key","client_secret":"never-log"})


def test_exact_tiktok_open_id_is_stored_opaquely_without_client_secret():
    service,provider,accounts=build("open-1","open-1"); account=PublishingAccountReference("a",PublishingPlatform.TIKTOK)
    service.reconnect(account,"credential",config())
    material=provider.retrieve(CredentialReference("credential",account)).material.reveal()
    assert json.loads(material)["open_id"]=="open-1" and "never-log" not in material and accounts.updated


def test_tiktok_open_id_mismatch_does_not_store():
    service,provider,_=build("open-1","other"); account=PublishingAccountReference("a",PublishingPlatform.TIKTOK)
    try: service.reconnect(account,"credential",config())
    except TikTokReconnectError: pass
    else: raise AssertionError("mismatch accepted")
    assert not provider.retrieve(CredentialReference("credential",account)).material


def test_pending_tiktok_identity_is_replaced_by_authorized_open_id():
    service,provider,accounts=build("pending-tiktok:local","authorized-open-id"); account=PublishingAccountReference("a",PublishingPlatform.TIKTOK)
    service.reconnect(account,"credential",config())
    assert accounts.updated[0]["account_identifier"] == "authorized-open-id"
    assert provider.retrieve(CredentialReference("credential",account)).material


def test_tiktok_configuration_repr_redacts_secret():
    assert "never-log" not in repr(TikTokOAuthConfiguration.from_json(config()))
