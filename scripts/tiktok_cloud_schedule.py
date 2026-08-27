"""Interactive one-video public scheduling check for the Cloudflare Worker."""
from datetime import datetime
from getpass import getpass
from pathlib import Path

from app.application.tiktok_cloud_schedule import TikTokCloudScheduler, TikTokCloudScheduleError
from app.security.publishing_credentials import NativeWindowsCredentialManagerBackend


TOKEN_TARGET = "AI-Media-Studio-TikTok-Scheduler"


def _desktop_token() -> str:
    try:
        value = NativeWindowsCredentialManagerBackend().read(TOKEN_TARGET)
    except Exception:
        value = None
    if not value:
        raise TikTokCloudScheduleError(
            "Desktop scheduler token is missing from Windows Credential Manager."
        )
    try:
        encoding = "utf-16-le" if b"\x00" in value else "utf-8"
        token = value.decode(encoding).rstrip("\x00").strip()
    except UnicodeError:
        token = ""
    if not token:
        raise TikTokCloudScheduleError(
            "Desktop scheduler token could not be read from Windows Credential Manager."
        )
    return token


def main() -> int:
    print("PUBLIC TIKTOK SCHEDULER — the video will become public at the selected time.")
    try:
        token = _desktop_token()
        video = Path(input("Full MP4 path: ").strip().strip('"'))
        endpoint = input("Cloudflare R2 S3 endpoint: ").strip()
        access = getpass("R2 Access Key ID (hidden): ").strip()
        secret = getpass("R2 Secret Access Key (hidden): ").strip()
        account = int(input("MuAPI TikTok account ID [1014]: ").strip() or "1014")
        caption = input("TikTok caption: ").strip()
        when = datetime.fromisoformat(input(
            "Posting time with timezone (example 2026-08-28T09:00:00-07:00): "
        ).strip())
        result = TikTokCloudScheduler(
            worker_url="https://ai-media-studio-tiktok-scheduler.sajjad-ai-media.workers.dev",
            desktop_token=token,
            r2_endpoint=endpoint,
            r2_access_key=access,
            r2_secret_key=secret,
        ).schedule(video_path=video, account_id=account, title=caption, scheduled_at=when)
        print("SCHEDULED", result.job_id, result.scheduled_at)
        return 0
    except (TikTokCloudScheduleError, ValueError) as error:
        print("FAILED:", error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
