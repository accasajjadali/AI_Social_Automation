"""Explicit, user-directed YouTube OAuth reconnect boundary.

This module is deliberately absent from queue and publishing execution.  It
opens the system browser only after the Accounts UI has obtained consent and a
user-selected desktop-client configuration.  The resulting opaque credential
is stored solely through the injected Windows Credential Manager provider.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.security.publishing_credentials import CredentialMaterial


class YouTubeReconnectError(ValueError):
    """Safe, actionable reconnect failure without provider details."""


class YouTubeOAuthReconnectService:
    def __init__(self, *, workspace_id: str, onboarding, accounts, scopes: list[str], callback_port: int,
                 flow_factory=None, channel_resolver=None, now=None) -> None:
        if not isinstance(workspace_id, str) or not workspace_id.strip():
            raise ValueError("Workspace identifier is required.")
        if not isinstance(scopes, list) or not all(isinstance(scope, str) and scope.strip() for scope in scopes):
            raise ValueError("OAuth scopes are required.")
        self.workspace_id, self.onboarding, self.accounts = workspace_id, onboarding, accounts
        self.scopes, self.callback_port = tuple(scopes), callback_port
        self.flow_factory = flow_factory or self._default_flow_factory
        self.channel_resolver = channel_resolver or self._default_channel_resolver
        self.now = now or (lambda: datetime.now(timezone.utc))

    def reconnect(self, account: PublishingAccountReference, credential_id: str, client_configuration: str | Path):
        if not isinstance(account, PublishingAccountReference) or account.platform is not PublishingPlatform.YOUTUBE:
            raise YouTubeReconnectError("Select a YouTube account to reconnect.")
        path = Path(client_configuration) if isinstance(client_configuration, (str, Path)) else None
        if path is None or not path.is_file():
            raise YouTubeReconnectError("Select the approved OAuth desktop-client JSON file.")
        stored_account = self.accounts.get(self.workspace_id, account.account_id)
        if stored_account is None or stored_account.platform != "youtube":
            raise YouTubeReconnectError("The selected YouTube account is unavailable.")
        expected_channel = stored_account.channel_id
        if not isinstance(expected_channel, str) or not expected_channel.strip():
            raise YouTubeReconnectError("The expected YouTube channel must be configured before reconnecting.")
        try:
            flow = self.flow_factory(str(path), list(self.scopes))
            credentials = flow.run_local_server(port=self.callback_port, open_browser=True)
            material = CredentialMaterial(credentials.to_json())
            channel_id = self.channel_resolver(material)
        except YouTubeReconnectError:
            raise
        except Exception:
            raise YouTubeReconnectError("YouTube authorization did not complete. Try reconnecting again.") from None
        if channel_id != expected_channel:
            raise YouTubeReconnectError("The authorized channel does not match the selected account.")
        try:
            connection = self.onboarding.connect(account, credential_id, material)
            self.accounts.update(self.workspace_id, account.account_id, status="connected", is_active=True,
                                 last_connected_at=self.now(), last_validation_at=self.now())
            return connection
        except Exception:
            raise YouTubeReconnectError("Credential storage could not complete. Try reconnecting again.") from None

    @staticmethod
    def _default_flow_factory(path: str, scopes: list[str]):
        from google_auth_oauthlib.flow import InstalledAppFlow
        return InstalledAppFlow.from_client_secrets_file(path, scopes)

    @staticmethod
    def _default_channel_resolver(material: CredentialMaterial) -> str:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        credentials = Credentials.from_authorized_user_info(__import__("json").loads(material.reveal()))
        items = build("youtube", "v3", credentials=credentials, cache_discovery=False).channels().list(part="id", mine=True).execute().get("items", [])
        if not items or not isinstance(items[0].get("id"), str):
            raise YouTubeReconnectError("No usable YouTube channel was returned.")
        return items[0]["id"]
