"""Concrete, injectable Meta Graph transports for Page videos and IG Reels."""
from __future__ import annotations

import mimetypes
from pathlib import Path
from time import sleep
from urllib.parse import urlencode
from uuid import uuid4

from app.platforms.http_json import JsonHttpClient, PublishingHttpError, UrllibJsonHttpClient


class MetaGraphTransportError(PublishingHttpError):
    pass


def _required(payload: dict, name: str) -> str:
    value = payload.get(name)
    if not isinstance(value, str) or not value.strip():
        raise MetaGraphTransportError("Meta Graph returned an incomplete response.")
    return value.strip()


def _form(values: dict[str, object]) -> bytes:
    return urlencode({key: str(value) for key, value in values.items()}).encode("utf-8")


def _multipart(fields: dict[str, str], file_path: Path) -> tuple[bytes, str]:
    boundary = f"ai-social-{uuid4().hex}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.extend((f"--{boundary}\r\n".encode(), f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(), value.encode(), b"\r\n"))
    mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    chunks.extend((f"--{boundary}\r\n".encode(), f'Content-Disposition: form-data; name="source"; filename="{file_path.name}"\r\n'.encode(), f"Content-Type: {mime}\r\n\r\n".encode(), file_path.read_bytes(), b"\r\n", f"--{boundary}--\r\n".encode()))
    return b"".join(chunks), boundary


class MetaGraphApiTransport:
    """Official Graph API request sequence, inactive until explicitly injected."""

    def __init__(self, client: JsonHttpClient | None = None, *, api_version: str = "v23.0", poll_attempts: int = 20, poll_interval_seconds: float = 3.0, sleeper=sleep) -> None:
        self.client = client or UrllibJsonHttpClient()
        self.api_version = api_version
        self.poll_attempts = poll_attempts
        self.poll_interval_seconds = poll_interval_seconds
        self.sleeper = sleeper

    @property
    def graph(self) -> str:
        return f"https://graph.facebook.com/{self.api_version}"

    def publish_facebook_page_video(self, page_id: str, media_path: Path, title: str, caption: str, access_token: str) -> dict:
        path = Path(media_path)
        if not path.is_file() or path.stat().st_size <= 0:
            raise MetaGraphTransportError("Facebook video file is unavailable.")
        body, boundary = _multipart({"access_token": access_token, "title": title, "description": caption}, path)
        result = self.client.request("POST", f"{self.graph}/{page_id}/videos", headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, body=body).payload
        video_id = _required(result, "id")
        return {"id": video_id, "permalink_url": result.get("permalink_url")}

    def publish_instagram_reel(self, instagram_user_id: str, media_path: Path, caption: str, access_token: str) -> dict:
        path = Path(media_path)
        if not path.is_file() or path.stat().st_size <= 0:
            raise MetaGraphTransportError("Instagram Reel file is unavailable.")
        created = self.client.request("POST", f"{self.graph}/{instagram_user_id}/media", headers={"Content-Type": "application/x-www-form-urlencoded"}, body=_form({"media_type": "REELS", "upload_type": "resumable", "caption": caption, "access_token": access_token})).payload
        container_id = _required(created, "id")
        upload_uri = _required(created, "uri")
        self.client.request("POST", upload_uri, headers={"Authorization": f"OAuth {access_token}", "Content-Type": "application/octet-stream", "offset": "0", "file_size": str(path.stat().st_size)}, body=path.read_bytes())
        for attempt in range(self.poll_attempts):
            status = self.client.request("GET", f"{self.graph}/{container_id}?{urlencode({'fields': 'status_code,status', 'access_token': access_token})}").payload
            code = str(status.get("status_code", "")).upper()
            if code == "FINISHED":
                break
            if code in {"ERROR", "EXPIRED"}:
                raise MetaGraphTransportError("Instagram Reel processing failed.")
            if attempt + 1 < self.poll_attempts:
                self.sleeper(self.poll_interval_seconds)
        else:
            raise MetaGraphTransportError("Instagram Reel processing did not finish in time.")
        published = self.client.request("POST", f"{self.graph}/{instagram_user_id}/media_publish", headers={"Content-Type": "application/x-www-form-urlencoded"}, body=_form({"creation_id": container_id, "access_token": access_token})).payload
        media_id = _required(published, "id")
        details = self.client.request("GET", f"{self.graph}/{media_id}?{urlencode({'fields': 'permalink', 'access_token': access_token})}").payload
        return {"id": media_id, "permalink": details.get("permalink")}
