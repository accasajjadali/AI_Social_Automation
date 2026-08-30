"""Synchronize the TikTok Worker and desktop API token without displaying it."""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.application.folder_tiktok_cloud import CONFIG_TARGET, _decode
from app.security.publishing_credentials import NativeWindowsCredentialManagerBackend


TOKEN_TARGET = "AI-Media-Studio-TikTok-Scheduler"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKER_ROOT = PROJECT_ROOT / "cloudflare" / "tiktok-scheduler"


def _npx_command() -> list[str]:
    candidate = shutil.which("npx.cmd")
    if candidate is None:
        candidate = str(
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "nodejs"
            / "npx.cmd"
        )
    if not Path(candidate).is_file():
        raise RuntimeError("Node.js npx.cmd is unavailable.")
    command_processor = os.environ.get("ComSpec", r"C:\Windows\System32\cmd.exe")
    return [
        command_processor,
        "/d",
        "/s",
        "/c",
        f'""{candidate}" wrangler secret put DESKTOP_API_TOKEN"',
    ]


def _verify(worker_url: str, token: str) -> None:
    request = Request(
        f"{worker_url.rstrip('/')}/v1/jobs/token-sync-check",
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=30):
            pass
    except HTTPError as error:
        if error.code == 404:
            return
        raise RuntimeError(f"Worker token verification returned HTTP {error.code}.") from error
    raise RuntimeError("Worker token verification returned an unexpected response.")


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
        )
        if completed.returncode != 0:
            print("FAILED: Cloudflare did not accept the replacement Worker secret.")
            return 1
        _verify(str(configuration["worker_url"]), token)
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
