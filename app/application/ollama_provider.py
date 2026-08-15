"""Local-only Ollama provider with strict loopback and bounded requests."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from app.application.ai_engine import (
    AiCapabilities,
    AiProviderStatus,
    AiProviderUnavailableError,
    AiRequest,
    AiResponse,
)


@dataclass(frozen=True)
class OllamaAiProvider:
    model: str = "moondream:latest"
    text_model: str = "qwen2.5:1.5b"
    base_url: str = "http://127.0.0.1:11434"
    timeout_seconds: float = 600.0
    _opener: object = field(default=urlopen, repr=False, compare=False)

    def __post_init__(self) -> None:
        parsed = urlparse(self.base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Ollama must use a local loopback HTTP address.")
        if not self.model.strip() or not self.text_model.strip() or self.timeout_seconds <= 0:
            raise ValueError("Ollama vision model, text model, and timeout are required.")

    @property
    def status(self) -> AiProviderStatus:
        return AiProviderStatus(
            "ollama",
            f"Ollama (local: vision={self.model}, text={self.text_model})",
            AiCapabilities(chat=True, structured_json=True, vision=True),
            True,
            True,
            "local loopback",
        )

    def complete(self, request: AiRequest) -> AiResponse:
        vision = bool(request.images)
        payload = {
            "model": self.model if vision else self.text_model,
            "stream": False,
            "keep_alive": "30m",
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
            },
        }
        payload["prompt"] = request.prompt
        if vision:
            # Ollama's generate endpoint is the widest-compatible vision
            # transport, including Moondream builds that reject images on chat.
            payload["images"] = list(request.images)
        if request.require_json:
            payload["format"] = "json"
        http_request = Request(
            f"{self.base_url.rstrip('/')}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self._opener(http_request, timeout=self.timeout_seconds) as response:
                decoded = json.loads(response.read().decode("utf-8"))
            text = decoded["response"]
            structured = json.loads(text) if request.require_json else None
            if not isinstance(text, str) or not text.strip():
                raise ValueError
            if request.require_json and not isinstance(structured, dict):
                raise ValueError
            return AiResponse("ollama", text, structured)
        except HTTPError as error:
            detail = "request rejected"
            try:
                body = json.loads(error.read().decode("utf-8"))
                if isinstance(body.get("error"), str) and body["error"].strip():
                    detail = body["error"].strip()[:240]
            except Exception:
                pass
            raise AiProviderUnavailableError(
                f"Local Ollama rejected the generation request: {detail}."
            ) from error
        except Exception as error:
            raise AiProviderUnavailableError(
                "Local Ollama generation did not complete. Confirm Ollama is running and the configured model is installed."
            ) from error
