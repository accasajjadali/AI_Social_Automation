"""TikTok Content Posting API transport with explicit, fail-closed controls."""
from __future__ import annotations

import json
import mimetypes
from dataclasses import dataclass
from pathlib import Path
from time import sleep
from typing import Mapping

from app.platforms.http_json import JsonHttpClient, PublishingHttpError, UrllibJsonHttpClient


class TikTokTransportError(PublishingHttpError):
    pass


@dataclass(frozen=True)
class TikTokUploadRequest:
    media_path: Path
    title: str
    privacy_level: str
    allow_comments: bool
    allow_duet: bool
    allow_stitch: bool
    user_confirmed: bool
    music_usage_confirmed: bool
    audited_client: bool


class TikTokPublishingBoundary:
    """Direct-post FILE_UPLOAD implementation; no token is persisted here."""

    base_url = "https://open.tiktokapis.com/v2/post/publish"

    def __init__(self, client: JsonHttpClient | None = None, *, chunk_size: int = 10_000_000, poll_attempts: int = 20, poll_interval_seconds: float = 3.0, sleeper=sleep) -> None:
        self.client = client or UrllibJsonHttpClient()
        self.chunk_size = chunk_size
        self.poll_attempts = poll_attempts
        self.poll_interval_seconds = poll_interval_seconds
        self.sleeper = sleeper

    @staticmethod
    def _headers(access_token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json; charset=UTF-8"}

    @staticmethod
    def _data(payload: dict, *names: str):
        error = payload.get("error") or {}
        if error.get("code") not in {None, "ok"}:
            raise TikTokTransportError("TikTok rejected the publishing request.")
        value = payload.get("data") or {}
        for name in names:
            if name not in value:
                raise TikTokTransportError("TikTok returned an incomplete response.")
        return value

    @staticmethod
    def _token(credentials: str | Mapping[str, object]) -> str:
        token = credentials if isinstance(credentials, str) else credentials.get("access_token")
        if not isinstance(token, str) or not token.strip():
            raise TikTokTransportError("TikTok credentials are unavailable.")
        return token.strip()

    @staticmethod
    def _request(upload, credentials: str | Mapping[str, object]) -> TikTokUploadRequest:
        if isinstance(upload, TikTokUploadRequest):
            return upload
        privacy = {"private": "SELF_ONLY", "friends": "MUTUAL_FOLLOW_FRIENDS", "public": "PUBLIC_TO_EVERYONE"}.get(str(getattr(upload, "privacy_level", "")), str(getattr(upload, "privacy_level", "")))
        audited = bool(credentials.get("content_posting_audited", False)) if isinstance(credentials, Mapping) else False
        return TikTokUploadRequest(Path(upload.local_file_path), str(getattr(upload, "caption", "")), privacy, bool(getattr(upload, "allow_comments", False)), bool(getattr(upload, "allow_duet", False)), bool(getattr(upload, "allow_stitch", False)), getattr(upload, "user_confirmed", False) is True, getattr(upload, "music_usage_confirmed", False) is True, audited)

    def query_creator_info(self, access_token: str) -> dict:
        token = self._token(access_token)
        result = self.client.request("POST", f"{self.base_url}/creator_info/query/", headers=self._headers(token), body=b"{}").payload
        return self._data(result, "creator_nickname", "privacy_level_options", "max_video_post_duration_sec")

    def initialise(self, access_token, upload, creator_info: dict | None = None) -> dict:
        token = self._token(access_token)
        upload = self._request(upload, access_token)
        path = Path(upload.media_path)
        if not path.is_file() or path.stat().st_size <= 0:
            raise TikTokTransportError("TikTok video file is unavailable.")
        if upload.user_confirmed is not True or upload.music_usage_confirmed is not True:
            raise TikTokTransportError("TikTok publishing requires current explicit confirmation.")
        if len(upload.title) > 2200:
            raise TikTokTransportError("TikTok title is too long.")
        creator_info = creator_info or self.query_creator_info(token)
        options = tuple(creator_info.get("privacy_level_options") or ())
        if upload.privacy_level not in options:
            raise TikTokTransportError("TikTok privacy is unavailable for this creator.")
        if not upload.audited_client and upload.privacy_level != "SELF_ONLY":
            raise TikTokTransportError("Unaudited TikTok clients may only publish privately.")
        size = path.stat().st_size
        chunk = min(self.chunk_size, size)
        # TikTok defines total_chunk_count as floor(video_size / chunk_size).
        # Any trailing bytes belong to the final chunk rather than a separate,
        # potentially undersized request.
        count = max(size // chunk, 1)
        body = {"post_info": {"title": upload.title, "privacy_level": upload.privacy_level, "disable_comment": not upload.allow_comments, "disable_duet": not upload.allow_duet, "disable_stitch": not upload.allow_stitch, "brand_content_toggle": False, "brand_organic_toggle": False}, "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}}
        if upload.allow_comments and creator_info.get("comment_disabled") is True:
            raise TikTokTransportError("TikTok comments are unavailable for this creator.")
        if upload.allow_duet and creator_info.get("duet_disabled") is True:
            raise TikTokTransportError("TikTok Duet is unavailable for this creator.")
        if upload.allow_stitch and creator_info.get("stitch_disabled") is True:
            raise TikTokTransportError("TikTok Stitch is unavailable for this creator.")
        result = self.client.request("POST", f"{self.base_url}/video/init/", headers=self._headers(token), body=json.dumps(body).encode()).payload
        return self._data(result, "publish_id", "upload_url")

    def transfer(self, access_token: str, upload: TikTokUploadRequest, session: dict) -> dict:
        del access_token
        path = Path(upload.media_path)
        total = path.stat().st_size
        url = session["upload_url"]
        content_type = mimetypes.guess_type(path.name)[0] or "video/mp4"
        chunk_size = min(self.chunk_size, total)
        chunk_count = max(total // chunk_size, 1)
        with path.open("rb") as stream:
            offset = 0
            for chunk_index in range(chunk_count):
                # Merge every trailing byte into the final chunk. TikTok permits
                # that final request to exceed chunk_size (up to its documented
                # final-chunk limit) and rejects an extra undersized remainder.
                amount = chunk_size if chunk_index + 1 < chunk_count else total - offset
                chunk = stream.read(amount)
                if len(chunk) != amount:
                    raise TikTokTransportError("TikTok video file changed during upload.")
                end = offset + len(chunk) - 1
                self.client.request("PUT", url, headers={"Content-Type": content_type, "Content-Length": str(len(chunk)), "Content-Range": f"bytes {offset}-{end}/{total}"}, body=chunk)
                offset = end + 1
        return {"publish_id": session["publish_id"]}

    def publish(self, access_token: str, upload: TikTokUploadRequest, transfer: dict) -> dict:
        del access_token, upload
        return transfer

    def poll(self, access_token, publish_id: str) -> dict:
        token = self._token(access_token)
        for attempt in range(self.poll_attempts):
            response = self.client.request("POST", f"{self.base_url}/status/fetch/", headers=self._headers(token), body=json.dumps({"publish_id": publish_id}).encode()).payload
            data = self._data(response, "status")
            status = str(data["status"]).upper()
            if status in {"PUBLISH_COMPLETE", "SEND_TO_USER_INBOX"}:
                return data
            if status == "FAILED":
                raise TikTokTransportError("TikTok video processing failed.")
            if attempt + 1 < self.poll_attempts:
                self.sleeper(self.poll_interval_seconds)
        raise TikTokTransportError("TikTok video processing did not finish in time.")

    def post_video(self, access_token: str, upload: TikTokUploadRequest) -> dict:
        creator = self.query_creator_info(access_token)
        session = self.initialise(access_token, upload, creator)
        transfer = self.transfer(access_token, upload, session)
        return self.poll(access_token, self.publish(access_token, upload, transfer)["publish_id"])
