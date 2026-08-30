"""One-time secure TikTok cloud configuration for AI Media Studio."""
from getpass import getpass
import json

from app.application.folder_tiktok_cloud import CONFIG_TARGET
from app.security.publishing_credentials import NativeWindowsCredentialManagerBackend
from app.config import load_settings
from app.services.container import ServiceContainer
from app.application.desktop_bootstrap import _workspace


TOKEN_TARGET = "AI-Media-Studio-TikTok-Scheduler"
WORKER_URL = "https://ai-media-studio-tiktok-scheduler.sajjad-ai-media.workers.dev"


def _decode(raw):
    encoding = "utf-16-le" if b"\x00" in raw else "utf-8"
    return raw.decode(encoding).rstrip("\x00").strip()


def main():
    backend = NativeWindowsCredentialManagerBackend()
    token = backend.read(TOKEN_TARGET)
    if not token:
        print("FAILED: Desktop scheduler token is missing from Windows Credential Manager.")
        return 1
    endpoint = input("Cloudflare R2 S3 endpoint: ").strip().strip('"')
    access = getpass("R2 Access Key ID (hidden): ").strip()
    secret = getpass("R2 Secret Access Key (hidden): ").strip()
    if not endpoint.startswith("https://") or not access or not secret:
        print("FAILED: R2 configuration is incomplete.")
        return 1
    value = {
        "worker_url": WORKER_URL,
        "desktop_token": _decode(token),
        "r2_endpoint": endpoint,
        "r2_access_key": access,
        "r2_secret_key": secret,
        "account_ids": {"trend.pulse97": 1014},
    }
    backend.write(CONFIG_TARGET, json.dumps(value, separators=(",", ":")).encode())

    services = ServiceContainer.build(load_settings())
    workspace = _workspace(services, None)
    existing = next(
        (
            account for account in services.accounts.list(workspace.id, platform="tiktok")
            if account.account_identifier == "trend.pulse97"
        ),
        None,
    )
    if existing is None:
        existing = services.accounts.create(
            workspace.id,
            "tiktok",
            "Trend Pulse",
            "trend.pulse97",
            "trend.pulse97",
            "Publishing is connected through MuAPI account 1014.",
        )
    elif not existing.is_active:
        existing = services.accounts.enable(workspace.id, existing.id)
    services.accounts.update(
        workspace.id,
        existing.id,
        status="connected",
        connection_status="connected",
        notes="Publishing is connected through MuAPI account 1014.",
    )
    print("SUCCESS: TikTok cloud automation configured and Trend Pulse registered in AI Media Studio.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
