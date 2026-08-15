"""Small injectable JSON HTTP boundary used by official publishing transports."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Mapping, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class PublishingHttpError(RuntimeError):
    """Safe network failure which never includes response bodies or credentials."""


@dataclass(frozen=True)
class HttpResult:
    status: int
    payload: dict


class JsonHttpClient(Protocol):
    def request(self, method: str, url: str, *, headers: Mapping[str, str] | None = None, body: bytes | None = None) -> HttpResult: ...


class UrllibJsonHttpClient:
    """Stdlib transport; callers inject a fake in focused tests."""

    def __init__(self, timeout_seconds: float = 60.0) -> None:
        self.timeout_seconds = timeout_seconds

    def request(self, method, url, *, headers=None, body=None) -> HttpResult:
        request = Request(url, data=body, headers=dict(headers or {}), method=method)
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                raw = response.read()
                status = int(response.status)
        except (HTTPError, URLError, TimeoutError, OSError) as error:
            raise PublishingHttpError("Publishing provider request failed.") from error
        if not raw:
            return HttpResult(status, {})
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise PublishingHttpError("Publishing provider returned an invalid response.") from error
        if not isinstance(payload, dict):
            raise PublishingHttpError("Publishing provider returned an invalid response.")
        return HttpResult(status, payload)
