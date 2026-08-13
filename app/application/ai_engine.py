"""Offline-safe, provider-neutral foundation for future AI features.

This module is deliberately transport-free.  Hosted provider identifiers are
registered as disabled placeholders; only the deterministic mock provider can
produce a response in the desktop application today.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import re
from typing import Mapping, Protocol


class AiEngineError(RuntimeError):
    """Base class for safe AI-engine failures."""


class AiProviderUnavailableError(AiEngineError):
    """Raised when a selected provider is unavailable in this installation."""


class AiRequestValidationError(AiEngineError):
    """Raised for invalid local-only generation requests."""


@dataclass(frozen=True)
class AiCapabilities:
    chat: bool = False
    structured_json: bool = False
    streaming: bool = False
    image: bool = False
    vision: bool = False

    def names(self) -> tuple[str, ...]:
        return tuple(
            name.replace("_", " ")
            for name, supported in (
                ("chat", self.chat),
                ("structured_json", self.structured_json),
                ("streaming", self.streaming),
                ("image", self.image),
                ("vision", self.vision),
            )
            if supported
        )


@dataclass(frozen=True)
class AiProviderStatus:
    provider_id: str
    display_name: str
    capabilities: AiCapabilities
    configured: bool
    enabled: bool
    connection_state: str
    is_default: bool = False


@dataclass(frozen=True)
class AiRequest:
    feature: str
    prompt: str
    temperature: float = 0.2
    max_tokens: int = 1024
    require_json: bool = False
    images: tuple[str, ...] = ()


@dataclass(frozen=True)
class AiResponse:
    provider_id: str
    text: str
    structured_data: Mapping[str, str] | None = None


class AiProvider(Protocol):
    """The sole provider boundary used by future AI product features."""

    @property
    def status(self) -> AiProviderStatus: ...

    def complete(self, request: AiRequest) -> AiResponse: ...


@dataclass(frozen=True)
class DisabledAiProvider:
    """Registered provider identity with no client, SDK, or network behavior."""

    _status: AiProviderStatus

    @property
    def status(self) -> AiProviderStatus:
        return self._status

    def complete(self, request: AiRequest) -> AiResponse:
        raise AiProviderUnavailableError(
            f"{self._status.display_name} is unavailable. Choose the local Mock provider or configure an approved provider."
        )


@dataclass(frozen=True)
class MockAiProvider:
    """Deterministic test/offline provider that never contacts a service."""

    _status: AiProviderStatus = field(
        default_factory=lambda: AiProviderStatus(
            provider_id="mock",
            display_name="Mock",
            capabilities=AiCapabilities(chat=True, structured_json=True),
            configured=True,
            enabled=True,
            connection_state="local deterministic",
        )
    )

    @property
    def status(self) -> AiProviderStatus:
        return self._status

    def complete(self, request: AiRequest) -> AiResponse:
        digest = sha256(f"{request.feature}\x00{request.prompt}".encode("utf-8")).hexdigest()[:16]
        text = f"Mock suggestion for {request.feature}: {digest}"
        data = {"feature": request.feature, "suggestion_id": digest} if request.require_json else None
        if request.feature == "metadata" and request.require_json and "Requested outputs:" in request.prompt:
            requested = re.findall(r"^- ([a-z_]+): (\d+) ", request.prompt, flags=re.MULTILINE)
            topic = next((line[7:] for line in request.prompt.splitlines() if line.startswith("Topic: ")), "content")
            data = {"values": {name: tuple(f"{topic} {name.replace('_', ' ')} {i + 1} {digest}" for i in range(int(count))) for name, count in requested}, "warnings": ()}
        return AiResponse(provider_id="mock", text=text, structured_data=data)


_PLACEHOLDERS = (
    ("openai", "OpenAI", AiCapabilities(chat=True, structured_json=True, streaming=True, image=True, vision=True)),
    ("gemini", "Gemini", AiCapabilities(chat=True, structured_json=True, streaming=True, image=True, vision=True)),
    ("claude", "Claude", AiCapabilities(chat=True, structured_json=True, streaming=True, vision=True)),
    ("grok", "Grok", AiCapabilities(chat=True, structured_json=True, streaming=True, vision=True)),
    ("deepseek", "DeepSeek", AiCapabilities(chat=True, structured_json=True, streaming=True)),
    ("ollama", "Ollama (local)", AiCapabilities(chat=True, structured_json=True, streaming=True, vision=True)),
)


class AiEngine:
    """One injected, non-persistent provider selection and request boundary."""

    def __init__(
        self,
        providers: tuple[AiProvider, ...],
        *,
        default_provider_id: str | None = "mock",
        feature_provider_overrides: Mapping[str, str] | None = None,
        default_temperature: float = 0.2,
        default_max_tokens: int = 1024,
    ) -> None:
        self._providers = {provider.status.provider_id: provider for provider in providers}
        if not self._providers:
            raise ValueError("At least one AI provider must be registered.")
        self._default_provider_id = default_provider_id
        self._feature_provider_overrides = dict(feature_provider_overrides or {})
        self._provider_enabled = {provider_id: provider.status.enabled for provider_id, provider in self._providers.items()}
        self._default_temperature = self._validate_temperature(default_temperature)
        self._default_max_tokens = self._validate_max_tokens(default_max_tokens)
        if default_provider_id is not None and default_provider_id not in self._providers:
            raise ValueError("The default AI provider must be registered.")
        if any(provider_id not in self._providers for provider_id in self._feature_provider_overrides.values()):
            raise ValueError("Every feature override must name a registered AI provider.")

    @classmethod
    def offline_default(
        cls,
        *,
        default_provider_id: str | None = "mock",
        feature_provider_overrides: Mapping[str, str] | None = None,
        default_temperature: float = 0.2,
        default_max_tokens: int = 1024,
        local_providers: tuple[AiProvider, ...] = (),
    ) -> "AiEngine":
        providers: list[AiProvider] = [MockAiProvider(), *local_providers]
        registered = {provider.status.provider_id for provider in providers}
        providers.extend(
            DisabledAiProvider(AiProviderStatus(provider_id, display_name, capabilities, False, False, "disabled"))
            for provider_id, display_name, capabilities in _PLACEHOLDERS if provider_id not in registered
        )
        return cls(tuple(providers), default_provider_id=default_provider_id,
                   feature_provider_overrides=feature_provider_overrides,
                   default_temperature=default_temperature, default_max_tokens=default_max_tokens)

    def statuses(self) -> tuple[AiProviderStatus, ...]:
        return tuple(
            self._current_status(provider_id, provider)
            for provider_id, provider in self._providers.items()
        )

    def provider_for(self, feature: str) -> AiProviderStatus:
        provider_id = self._feature_provider_overrides.get(self._validate_feature(feature), self._default_provider_id)
        if provider_id is None:
            raise AiProviderUnavailableError("No AI provider is selected. The application remains available offline.")
        return self._current_status(provider_id, self._providers[provider_id])

    def capabilities_for(self, provider_id: str) -> AiCapabilities:
        provider = self._providers.get(provider_id)
        if provider is None:
            raise AiProviderUnavailableError("The requested AI provider is not registered.")
        return self._current_status(provider_id, provider).capabilities

    def generate(
        self, feature: str, prompt: str, *, temperature: float | None = None,
        max_tokens: int | None = None, require_json: bool = False,
        images: tuple[str, ...] = (),
    ) -> AiResponse:
        feature = self._validate_feature(feature)
        if not isinstance(prompt, str) or not prompt.strip():
            raise AiRequestValidationError("An AI request needs non-empty input.")
        selected = self.provider_for(feature)
        if not selected.enabled or not selected.configured:
            raise AiProviderUnavailableError(
                f"{selected.display_name} is unavailable. The application remains available offline."
            )
        if require_json and not selected.capabilities.structured_json:
            raise AiProviderUnavailableError(f"{selected.display_name} does not support structured JSON output.")
        if not isinstance(images, tuple) or any(not isinstance(image, str) or not image for image in images):
            raise AiRequestValidationError("AI images must be non-empty base64 strings.")
        if images and not selected.capabilities.vision:
            raise AiProviderUnavailableError(f"{selected.display_name} does not support vision input.")
        request = AiRequest(feature, prompt, self._validate_temperature(temperature if temperature is not None else self._default_temperature),
                            self._validate_max_tokens(max_tokens if max_tokens is not None else self._default_max_tokens), require_json, images)
        return self._providers[selected.provider_id].complete(request)

    def set_default_provider(self, provider_id: str | None) -> None:
        if provider_id is not None and provider_id not in self._providers:
            raise AiProviderUnavailableError("The requested AI provider is not registered.")
        self._default_provider_id = provider_id

    def set_feature_provider(self, feature: str, provider_id: str | None) -> None:
        feature = self._validate_feature(feature)
        if provider_id is None:
            self._feature_provider_overrides.pop(feature, None)
        elif provider_id in self._providers:
            self._feature_provider_overrides[feature] = provider_id
        else:
            raise AiProviderUnavailableError("The requested AI provider is not registered.")

    def set_provider_enabled(self, provider_id: str, enabled: bool) -> None:
        if provider_id not in self._providers:
            raise AiProviderUnavailableError("The requested AI provider is not registered.")
        if not isinstance(enabled, bool):
            raise AiRequestValidationError("AI provider enabled state must be true or false.")
        self._provider_enabled[provider_id] = enabled

    def _current_status(self, provider_id: str, provider: AiProvider) -> AiProviderStatus:
        status = provider.status
        return AiProviderStatus(
            provider_id=status.provider_id,
            display_name=status.display_name,
            capabilities=status.capabilities,
            configured=status.configured,
            enabled=self._provider_enabled[provider_id],
            connection_state=status.connection_state,
            is_default=provider_id == self._default_provider_id,
        )

    @staticmethod
    def _validate_feature(value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise AiRequestValidationError("An AI feature identifier is required.")
        return value.strip()

    @staticmethod
    def _validate_temperature(value: float) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= float(value) <= 2:
            raise AiRequestValidationError("AI temperature must be between 0 and 2.")
        return float(value)

    @staticmethod
    def _validate_max_tokens(value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise AiRequestValidationError("AI max tokens must be a positive integer.")
        return value
