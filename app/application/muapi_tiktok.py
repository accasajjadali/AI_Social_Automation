"""MuAPI TikTok publishing with temporary private R2 media delivery."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import time
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


class MuApiTikTokError(RuntimeError):
    """Sanitized TikTok provider failure."""


@dataclass(frozen=True)
class MuApiPublishResult:
    request_id: str
    status: str
    publish_id: str | None = None


class R2TemporaryVideo:
    """Upload one rendered video privately and expose only a short-lived GET URL."""

    def __init__(self, *, endpoint_url: str, access_key_id: str, secret_access_key: str,
                 bucket: str = "social-publishing-temp", client=None):
        if client is None:
            import boto3
            client = boto3.client(
                "s3", region_name="auto", endpoint_url=endpoint_url,
                aws_access_key_id=access_key_id,
                aws_secret_access_key=secret_access_key,
            )
        self.client = client
        self.bucket = bucket

    def upload(self, video_path: str | Path, *, expires_in: int = 21600) -> tuple[str, str]:
        path = Path(video_path)
        if not path.is_file() or path.suffix.lower() != ".mp4":
            raise MuApiTikTokError("Select an existing MP4 video for the private pilot.")
        key = f"tiktok-pilot/{uuid4().hex}/{path.name}"
        try:
            self.client.upload_file(
                str(path), self.bucket, key,
                ExtraArgs={"ContentType": "video/mp4"},
            )
            url = self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=expires_in,
            )
        except Exception as error:
            raise MuApiTikTokError("The private R2 video upload did not complete.") from error
        return key, url

    def delete(self, key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except Exception as error:
            raise MuApiTikTokError("TikTok completed, but the temporary R2 copy could not be removed.") from error


class MuApiTikTokClient:
    """Narrow MuAPI boundary; never logs keys, signed URLs, or provider responses."""

    def __init__(self, api_key: str, *, opener: Callable = urlopen,
                 base_url: str = "https://api.muapi.ai/api/v1"):
        if not api_key:
            raise MuApiTikTokError("A MuAPI production key is required.")
        self._api_key = api_key
        self._opener = opener
        self._base_url = base_url.rstrip("/")

    def publish_private(self, *, account_id: int, media_url: str, title: str) -> str:
        payload = {
            "account_id": int(account_id),
            "media_url": media_url,
            "title": title[:150],
            "privacy_level": "SELF_ONLY",
            "allow_comment": False,
            "allow_duet": False,
            "allow_stitch": False,
        }
        data = self._request("POST", "/tiktok-publish", payload)
        request_id = data.get("request_id") or data.get("id")
        if not isinstance(request_id, str) or not request_id:
            raise MuApiTikTokError("MuAPI did not return a publishing request identifier.")
        return request_id

    def status(self, request_id: str) -> MuApiPublishResult:
        data = self._request("GET", f"/predictions/{request_id}/result")
        status = str(data.get("status") or data.get("state") or "").lower()
        output = data.get("output") if isinstance(data.get("output"), dict) else {}
        publish_id = output.get("publish_id") or data.get("publish_id")
        return MuApiPublishResult(request_id, status, str(publish_id) if publish_id else None)

    def wait(self, request_id: str, *, timeout_seconds: int = 900,
             interval_seconds: int = 5, sleeper: Callable[[float], None] = time.sleep) -> MuApiPublishResult:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            result = self.status(request_id)
            if result.status in {"completed", "succeeded"}:
                return result
            if result.status in {"failed", "cancelled", "canceled"}:
                raise MuApiTikTokError("MuAPI reported that the private TikTok pilot failed.")
            sleeper(interval_seconds)
        raise MuApiTikTokError("The TikTok pilot is still processing; the temporary R2 copy was preserved.")

    def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(
            f"{self._base_url}{path}", data=body, method=method,
            headers={"x-api-key": self._api_key, "Content-Type": "application/json"},
        )
        try:
            with self._opener(request, timeout=60) as response:
                value = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            if error.code in {401, 403}:
                raise MuApiTikTokError("MuAPI rejected the key, balance, account, or TikTok permission.") from error
            raise MuApiTikTokError("MuAPI could not accept the TikTok publishing request.") from error
        except (URLError, TimeoutError, ValueError) as error:
            raise MuApiTikTokError("MuAPI could not be reached or returned an invalid response.") from error
        if not isinstance(value, dict):
            raise MuApiTikTokError("MuAPI returned an invalid publishing response.")
        return value
