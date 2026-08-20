"""Explicit local Meta OAuth reconnect for Facebook Pages and Instagram accounts."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import secrets
from threading import Event
from typing import Callable
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen
import webbrowser

from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.security.publishing_credentials import CredentialMaterial


class MetaReconnectError(ValueError):
    """Safe, actionable reconnect failure which never contains Meta secrets."""


@dataclass(frozen=True, repr=False)
class MetaOAuthConfiguration:
    app_id: str
    app_secret: str
    configuration_id: str | None = None

    @classmethod
    def from_json(cls, value: str) -> "MetaOAuthConfiguration":
        try:
            data = json.loads(value)
        except (TypeError, json.JSONDecodeError):
            raise MetaReconnectError("Enter the Meta App ID and App Secret in the connection window.") from None
        if not isinstance(data, dict):
            raise MetaReconnectError("Enter the Meta App ID and App Secret in the connection window.")
        app_id, app_secret = data.get("app_id"), data.get("app_secret")
        configuration_id = data.get("configuration_id") or None
        if not isinstance(app_id, str) or not app_id.strip() or not isinstance(app_secret, str) or not app_secret.strip():
            raise MetaReconnectError("Meta App ID and App Secret are required.")
        if configuration_id is not None and (not isinstance(configuration_id, str) or not configuration_id.strip()):
            raise MetaReconnectError("Meta configuration ID must be text when provided.")
        return cls(app_id.strip(), app_secret.strip(), configuration_id.strip() if configuration_id else None)

    def __repr__(self) -> str:
        return "<MetaOAuthConfiguration redacted>"


class MetaGraphOAuthClient:
    """Small official Graph OAuth boundary; tests inject a deterministic fake."""

    def __init__(self, graph_version: str = "v23.0", timeout_seconds: float = 60.0) -> None:
        self.graph_version, self.timeout_seconds = graph_version, timeout_seconds

    def exchange_code(self, configuration: MetaOAuthConfiguration, code: str, redirect_uri: str) -> str:
        query = urlencode({"client_id": configuration.app_id, "client_secret": configuration.app_secret,
                           "redirect_uri": redirect_uri, "code": code})
        payload = self._get_json(f"https://graph.facebook.com/{self.graph_version}/oauth/access_token?{query}")
        token = payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise MetaReconnectError("Meta did not return a usable access token.")
        return token

    def exchange_long_lived_token(self, configuration: MetaOAuthConfiguration, user_access_token: str) -> str:
        query = urlencode({
            "grant_type": "fb_exchange_token",
            "client_id": configuration.app_id,
            "client_secret": configuration.app_secret,
            "fb_exchange_token": user_access_token,
        })
        payload = self._get_json(
            f"https://graph.facebook.com/{self.graph_version}/oauth/access_token?{query}"
        )
        token = payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise MetaReconnectError("Meta did not return a usable long-lived access token.")
        return token

    def list_pages(self, user_access_token: str) -> tuple[dict, ...]:
        fields = "id,name,access_token,instagram_business_account{id,username}"
        url = f"https://graph.facebook.com/{self.graph_version}/me/accounts?" + urlencode({"fields": fields, "limit": "100", "access_token": user_access_token})
        pages: list[dict] = []
        while url:
            payload = self._get_json(url)
            data = payload.get("data")
            if not isinstance(data, list):
                raise MetaReconnectError("Meta did not return a usable Page list.")
            pages.extend(item for item in data if isinstance(item, dict))
            paging = payload.get("paging")
            next_url = paging.get("next") if isinstance(paging, dict) else None
            url = next_url if isinstance(next_url, str) and next_url.startswith("https://graph.facebook.com/") else ""
        return tuple(pages)

    def _get_json(self, url: str) -> dict:
        try:
            with urlopen(Request(url, headers={"Accept": "application/json"}), timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception:
            raise MetaReconnectError("Meta authorization could not be completed. Try connecting again.") from None
        if not isinstance(payload, dict) or isinstance(payload.get("error"), dict):
            raise MetaReconnectError("Meta authorization could not be completed. Try connecting again.")
        return payload


class LocalMetaAuthorizationRunner:
    """One-shot loopback callback opened only by the Accounts screen."""

    def __init__(self, callback_port: int, timeout_seconds: float = 180.0,
                 browser_open: Callable[[str], object] = webbrowser.open) -> None:
        self.callback_port, self.timeout_seconds, self.browser_open = callback_port, timeout_seconds, browser_open

    @property
    def redirect_uri(self) -> str:
        # Meta permits HTTP only for the localhost development hostname.  The
        # listener still binds to the loopback interface below.
        return f"http://localhost:{self.callback_port}/meta-oauth/callback"

    def authorize(self, configuration: MetaOAuthConfiguration, scopes: tuple[str, ...], state: str) -> str:
        result: dict[str, str] = {}
        completed = Event()
        expected_path = "/meta-oauth/callback"

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlparse(self.path)
                values = parse_qs(parsed.query)
                if parsed.path == expected_path:
                    for key in ("code", "state", "error"):
                        if values.get(key): result[key] = values[key][0]
                    completed.set()
                    body = b"Authorization received. You can close this browser tab and return to AI Media Studio."
                    self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
                else:
                    self.send_response(404); self.end_headers()
            def log_message(self, _format, *_args):
                return

        query = {"client_id": configuration.app_id, "redirect_uri": self.redirect_uri,
                 "response_type": "code", "state": state, "scope": ",".join(scopes)}
        if configuration.configuration_id:
            query["config_id"] = configuration.configuration_id
        server = HTTPServer(("127.0.0.1", self.callback_port), Handler)
        server.timeout = self.timeout_seconds
        try:
            self.browser_open("https://www.facebook.com/v23.0/dialog/oauth?" + urlencode(query))
            server.handle_request()
        finally:
            server.server_close()
        if not completed.is_set():
            raise MetaReconnectError("Meta authorization timed out. Try connecting again.")
        if result.get("state") != state:
            raise MetaReconnectError("Meta authorization could not be verified. Try connecting again.")
        if result.get("error") or not result.get("code"):
            raise MetaReconnectError("Meta authorization was cancelled or denied.")
        return result["code"]


class MetaOAuthReconnectService:
    SCOPES = ("pages_show_list", "pages_read_engagement", "pages_manage_posts",
              "instagram_basic", "instagram_content_publish", "business_management")

    def __init__(self, *, workspace_id: str, onboarding, accounts, callback_port: int = 8766,
                 oauth_client=None, authorization_runner=None, now=None) -> None:
        if not isinstance(workspace_id, str) or not workspace_id.strip():
            raise ValueError("Workspace identifier is required.")
        self.workspace_id, self.onboarding, self.accounts = workspace_id, onboarding, accounts
        self.oauth_client = oauth_client or MetaGraphOAuthClient()
        self.authorization_runner = authorization_runner or LocalMetaAuthorizationRunner(callback_port)
        self.now = now or (lambda: datetime.now(timezone.utc))

    def reconnect(self, account: PublishingAccountReference, credential_id: str, client_configuration: str):
        if not isinstance(account, PublishingAccountReference) or account.platform not in {PublishingPlatform.FACEBOOK, PublishingPlatform.INSTAGRAM}:
            raise MetaReconnectError("Select a Facebook or Instagram account to connect.")
        stored = self.accounts.get(self.workspace_id, account.account_id)
        if stored is None or stored.platform != account.platform.value:
            raise MetaReconnectError("The selected Meta account is unavailable.")
        expected = getattr(stored, "account_identifier", None)
        if not isinstance(expected, str) or not expected.strip():
            raise MetaReconnectError("Configure the exact Facebook Page ID or Instagram professional account ID first.")
        configuration = MetaOAuthConfiguration.from_json(client_configuration)
        state = secrets.token_urlsafe(32)
        try:
            code = self.authorization_runner.authorize(configuration, self.SCOPES, state)
            user_token = self.oauth_client.exchange_code(configuration, code, self.authorization_runner.redirect_uri)
            long_lived_token = self.oauth_client.exchange_long_lived_token(configuration, user_token)
            pages = self.oauth_client.list_pages(long_lived_token)
            selected = self._select_exact_account(account.platform, expected.strip(), pages)
            material = CredentialMaterial(json.dumps(selected, separators=(",", ":"), sort_keys=True))
        except MetaReconnectError:
            raise
        except Exception:
            raise MetaReconnectError("Meta authorization did not complete. Try connecting again.") from None
        try:
            connection = self.onboarding.connect(account, credential_id, material)
            self.accounts.update(self.workspace_id, account.account_id, status="connected", is_active=True,
                                 last_connected_at=self.now(), last_validation_at=self.now())
            return connection
        except Exception:
            raise MetaReconnectError("Credential storage could not complete. Try connecting again.") from None

    @classmethod
    def _select_exact_account(cls, platform: PublishingPlatform, expected: str, pages: tuple[dict, ...]) -> dict:
        for page in pages:
            page_id, page_token = page.get("id"), page.get("access_token")
            instagram = page.get("instagram_business_account")
            if platform is PublishingPlatform.FACEBOOK and page_id == expected and isinstance(page_token, str) and page_token:
                return {"provider": "facebook", "page_id": page_id, "page_access_token": page_token,
                        "access_token": page_token, "scopes": list(cls.SCOPES)}
            if platform is PublishingPlatform.INSTAGRAM and isinstance(instagram, dict) and instagram.get("id") == expected and isinstance(page_token, str) and page_token:
                return {"provider": "instagram", "page_id": page_id, "instagram_user_id": instagram["id"],
                        "access_token": page_token, "scopes": list(cls.SCOPES)}
        kind = "Facebook Page" if platform is PublishingPlatform.FACEBOOK else "Instagram professional account"
        raise MetaReconnectError(f"The authorized {kind} does not match the selected account.")
