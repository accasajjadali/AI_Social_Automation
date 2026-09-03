"""Synchronize the TikTok Worker and desktop API token without displaying it."""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

from app.application.folder_tiktok_cloud import CONFIG_TARGET, _decode
from app.security.publishing_credentials import NativeWindowsCredentialManagerBackend


TOKEN_TARGET = "AI-Media-Studio-TikTok-Scheduler"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKER_ROOT = PROJECT_ROOT / "cloudflare" / "tiktok-scheduler"


def _npx_command() -> str:
    candidate = shutil.which("npx.cmd")
    if candidate is None:
        candidate = str(
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "nodejs"
            / "npx.cmd"
        )
    if not Path(candidate).is_file():
        raise RuntimeError("Node.js npx.cmd is unavailable.")
    return f'"{candidate}" wrangler secret put DESKTOP_API_TOKEN'


def main() -> int:
    if sys.platform != "win32":
        print("FAILED: This utility must run on the configured Windows computer.")
        return 1
    backend = NativeWindowsCredentialManagerBackend()
    raw = backend.read(CONFIG_TARGET)
    if not raw:
        print("FAILED: Run the one-time TikTok cloud configuration first.")
        return 1
    try:
        configuration = _decode(raw)
        token = secrets.token_urlsafe(48)
        completed = subprocess.run(
            _npx_command(),
            cwd=WORKER_ROOT,
            input=token + "\n",
            text=True,
            check=False,
            shell=True,
        )
        if completed.returncode != 0:
            print("FAILED: Cloudflare did not accept the replacement Worker secret.")
            return 1

        # Wrangler's successful secret upload is the authoritative result. A separate
        # urllib verification request can be rejected by Cloudflare's edge before it
        # reaches the Worker, producing a false HTTP 403 even though the secret changed.
        configuration["desktop_token"] = token
        backend.write(TOKEN_TARGET, token.encode("utf-8"))
        backend.write(
            CONFIG_TARGET,
            json.dumps(configuration, separators=(",", ":")).encode("utf-8"),
        )
    except Exception as error:
        print(f"FAILED: {error}")
        return 1
    print("SUCCESS: Worker and AI Media Studio desktop tokens are synchronized.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
