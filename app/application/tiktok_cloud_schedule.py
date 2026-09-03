"""Stage one public TikTok post for the always-online Cloudflare scheduler."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


class TikTokCloudScheduleError(RuntimeError):
    pass


@dataclass(frozen=True)
class ScheduledTikTokJob:
    job_id: str
    status: str
    scheduled_at: str
    object_key: str


@dataclass(frozen=True)
class TikTokCloudJobStatus:
    job_id: str
    status: str
    scheduled_at: str
    publish_id: str | None = None


class TikTokCloudScheduler:
    def __init__(self, *, worker_url: str, desktop_token: str, r2_endpoint: str,
                 r2_access_key: str, r2_secret_key: str,
                 bucket: str = "social-publishing-temp", s3_client=None, opener=urlopen):
        if not worker_url.startswith("https://") or not desktop_token:
            raise TikTokCloudScheduleError("Cloud scheduler connection is incomplete.")
        if s3_client is None:
            import boto3
            s3_client = boto3.client("s3", region_name="auto", endpoint_url=r2_endpoint,
                                     aws_access_key_id=r2_access_key,
                                     aws_secret_access_key=r2_secret_key)
        self.worker_url = worker_url.rstrip("/")
        self.desktop_token = desktop_token
        self.bucket = bucket
        self.s3 = s3_client
        self.opener = opener

    def schedule(self, *, video_path: str | Path, account_id: int, title: str,
                 scheduled_at: datetime) -> ScheduledTikTokJob:
        path = Path(video_path)
        if not path.is_file() or path.suffix.lower() != ".mp4":
            raise TikTokCloudScheduleError("Select an existing MP4 video.")
        if scheduled_at.tzinfo is None:
            scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)
        when = scheduled_at.astimezone(timezone.utc)
        if when <= datetime.now(timezone.utc):
            raise TikTokCloudScheduleError("Choose a future posting time.")
        clean_title = title.strip()[:150]
        if not clean_title:
            raise TikTokCloudScheduleError("Enter a TikTok caption.")
        digest = _sha256_file(path)
        idem = hashlib.sha256(f"{account_id}:{digest}:{when.isoformat()}".encode()).hexdigest()
        object_key = f"tiktok-scheduled/{account_id}/{uuid4().hex}/{path.name}"
        try:
            self.s3.upload_file(
                str(path), self.bucket, object_key,
                ExtraArgs={"ContentType": "video/mp4"},
            )
        except Exception as error:
            raise TikTokCloudScheduleError(
                "R2 upload failed. Check the stored R2 Access Key ID, Secret Access Key, endpoint, and bucket permission."
            ) from error

        payload = json.dumps({"account_id": int(account_id), "object_key": object_key,
                              "title": clean_title, "scheduled_at": when.isoformat(),
                              "idempotency_key": idem}).encode()
        request = Request(f"{self.worker_url}/v1/jobs", data=payload, method="POST",
                          headers={"x-desktop-token": self.desktop_token,
                                   "content-type": "application/json",
                                   "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/152.0 Safari/537.36",
                                   "accept": "application/json"})
        try:
            with self.opener(request, timeout=60) as response:
                result = json.loads(response.read().decode())
        except HTTPError as error:
            self._cleanup(object_key)
            if error.code == 401:
                raise TikTokCloudScheduleError(
                    "Cloudflare Worker authentication failed. The desktop token does not match the deployed Worker secret."
                ) from error
            raise TikTokCloudScheduleError(
                f"Cloudflare Worker rejected the schedule request (HTTP {error.code})."
            ) from error
        except (URLError, TimeoutError) as error:
            self._cleanup(object_key)
            raise TikTokCloudScheduleError(
                "Cloudflare Worker could not be reached from this computer."
            ) from error
        except Exception as error:
            self._cleanup(object_key)
            raise TikTokCloudScheduleError(
                "Cloudflare Worker returned an invalid scheduling response."
            ) from error
        if not isinstance(result, dict) or not result.get("id"):
            self._cleanup(object_key)
            raise TikTokCloudScheduleError("Cloud scheduler returned an incomplete response.")
        return ScheduledTikTokJob(str(result["id"]), str(result.get("status", "queued")),
                                  str(result.get("scheduled_at", when.isoformat())), object_key)

    def status(self, job_id: str) -> TikTokCloudJobStatus:
        request = Request(
            f"{self.worker_url}/v1/jobs/{job_id}",
            headers={"x-desktop-token": self.desktop_token,
                     "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/152.0 Safari/537.36",
                     "accept": "application/json"},
        )
        try:
            with self.opener(request, timeout=60) as response:
                result = json.loads(response.read().decode())
        except Exception as error:
            raise TikTokCloudScheduleError("TikTok cloud status is unavailable.") from error
        if not isinstance(result, dict) or result.get("id") != job_id:
            raise TikTokCloudScheduleError("TikTok cloud status is incomplete.")
        return TikTokCloudJobStatus(
            job_id,
            str(result.get("status", "unknown")),
            str(result.get("scheduled_at", "")),
            str(result["publish_id"]) if result.get("publish_id") else None,
        )

    def _cleanup(self, object_key: str) -> None:
        try: self.s3.delete_object(Bucket=self.bucket, Key=object_key)
        except Exception: pass


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
