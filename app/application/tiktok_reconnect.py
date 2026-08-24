"""Explicit local TikTok desktop OAuth reconnect with PKCE and exact Open ID matching."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import secrets
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen
import webbrowser

from app.domain.publishing import PublishingAccountReference, PublishingPlatform
from app.security.publishing_credentials import CredentialMaterial


class TikTokReconnectError(ValueError):
    """Safe reconnect failure without token or client-secret details."""


@dataclass(frozen=True, repr=False)
class TikTokOAuthConfiguration:
    client_key: str
    client_secret: str

    @classmethod
    def from_json(cls, value: str):
        try: data = json.loads(value)
        except (TypeError, json.JSONDecodeError):
            raise TikTokReconnectError("Enter the TikTok Client Key and Client Secret in the connection window.") from None
        key, secret = data.get("client_key") if isinstance(data, dict) else None, data.get("client_secret") if isinstance(data, dict) else None
        if not isinstance(key, str) or not key.strip() or not isinstance(secret, str) or not secret.strip():
            raise TikTokReconnectError("TikTok Client Key and Client Secret are required.")
        return cls(key.strip(), secret.strip())

    def __repr__(self): return "<TikTokOAuthConfiguration redacted>"


class TikTokOAuthClient:
    def __init__(self, timeout_seconds: float = 60.0): self.timeout_seconds = timeout_seconds

    def exchange_code(self, configuration, code: str, verifier: str, redirect_uri: str) -> dict:
        body = urlencode({"client_key": configuration.client_key, "client_secret": configuration.client_secret,
                          "code": code, "grant_type": "authorization_code", "redirect_uri": redirect_uri,
                          "code_verifier": verifier}).encode("utf-8")
        request = Request("https://open.tiktokapis.com/v2/oauth/token/", data=body,
                          headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}, method="POST")
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception:
            raise TikTokReconnectError("TikTok authorization could not be completed. Try connecting again.") from None
        if not isinstance(payload, dict) or payload.get("error") or not isinstance(payload.get("access_token"), str) or not isinstance(payload.get("open_id"), str):
            raise TikTokReconnectError("TikTok did not return a usable account credential.")
        return payload


class LocalTikTokAuthorizationRunner:
    SCOPES = ("user.info.basic", "video.publish", "video.upload")

    def __init__(self, callback_port: int = 8767, timeout_seconds: float = 180.0, browser_open=webbrowser.open):
        self.callback_port, self.timeout_seconds, self.browser_open = callback_port, timeout_seconds, browser_open

    @property
    def redirect_uri(self): return f"http://localhost:{self.callback_port}/tiktok-oauth/callback/"

    def authorize(self, configuration, state: str):
        verifier = secrets.token_urlsafe(64)[:96]
        challenge = sha256(verifier.encode("ascii")).hexdigest()
        result = {}
        expected_path = "/tiktok-oauth/callback/"

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlparse(self.path); values = parse_qs(parsed.query)
                if parsed.path != expected_path: self.send_response(404); self.end_headers(); return
                for key in ("code", "state", "error", "error_description"):
                    if values.get(key): result[key] = values[key][0]
                body = b"Authorization received. You can close this tab and return to AI Media Studio."
                self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            def log_message(self, _format, *_args): return

        query = urlencode({"client_key": configuration.client_key, "response_type": "code",
                           "scope": ",".join(self.SCOPES), "redirect_uri": self.redirect_uri, "state": state,
                           "code_challenge": challenge, "code_challenge_method": "S256"})
        server = HTTPServer(("127.0.0.1", self.callback_port), Handler); server.timeout = self.timeout_seconds
        try:
            self.browser_open("https://www.tiktok.com/v2/auth/authorize/?" + query)
            server.handle_request()
        finally: server.server_close()
        if result.get("state") != state: raise TikTokReconnectError("TikTok authorization could not be verified. Try connecting again.")
        if result.get("error") or not result.get("code"): raise TikTokReconnectError("TikTok authorization was cancelled, denied, or timed out.")
        return result["code"], verifier


class TikTokOAuthReconnectService:
    def __init__(self, *, workspace_id: str, onboarding, accounts, callback_port: int = 8767,
                 oauth_client=None, authorization_runner=None, now=None):
        self.workspace_id, self.onboarding, self.accounts = workspace_id, onboarding, accounts
        self.oauth_client = oauth_client or TikTokOAuthClient()
        self.authorization_runner = authorization_runner or LocalTikTokAuthorizationRunner(callback_port)
        self.now = now or (lambda: datetime.now(timezone.utc))

    def reconnect(self, account: PublishingAccountReference, credential_id: str, client_configuration: str):
        if not isinstance(account, PublishingAccountReference) or account.platform is not PublishingPlatform.TIKTOK:
            raise TikTokReconnectError("Select a TikTok account to connect.")
        stored = self.accounts.get(self.workspace_id, account.account_id)
        if stored is None or stored.platform != "tiktok": raise TikTokReconnectError("The selected TikTok account is unavailable.")
        expected = getattr(stored, "account_identifier", None)
        if not isinstance(expected, str) or not expected.strip(): raise TikTokReconnectError("The TikTok account record is incomplete.")
        configuration = TikTokOAuthConfiguration.from_json(client_configuration)
        try:
            code, verifier = self.authorization_runner.authorize(configuration, secrets.token_urlsafe(32))
            payload = self.oauth_client.exchange_code(configuration, code, verifier, self.authorization_runner.redirect_uri)
        except TikTokReconnectError: raise
        except Exception: raise TikTokReconnectError("TikTok authorization did not complete. Try connecting again.") from None
        pending_identity = expected.startswith("pending-tiktok:")
        if not pending_identity and payload["open_id"] != expected.strip():
            raise TikTokReconnectError("The authorized TikTok account does not match the selected account.")
        stored_material = {key: payload[key] for key in ("access_token", "refresh_token", "open_id", "scope", "expires_in", "refresh_expires_in") if key in payload}
        try:
            connection = self.onboarding.connect(account, credential_id, CredentialMaterial(json.dumps(stored_material, separators=(",", ":"), sort_keys=True)))
            values = {"status": "connected", "is_active": True, "last_connected_at": self.now(),
                      "last_validation_at": self.now()}
            if pending_identity: values["account_identifier"] = payload["open_id"]
            self.accounts.update(self.workspace_id, account.account_id, **values)
            return connection
        except Exception: raise TikTokReconnectError("Credential storage could not complete. Try connecting again.") from None
