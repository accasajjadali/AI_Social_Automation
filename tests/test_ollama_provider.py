import io
import json
from urllib.error import HTTPError

import pytest

from app.application.ai_engine import AiEngine, AiProviderUnavailableError
from app.application.ollama_provider import OllamaAiProvider


class _Response:
    def __init__(self, payload): self.payload = payload
    def __enter__(self): return self
    def __exit__(self, *_args): return False
    def read(self): return json.dumps(self.payload).encode("utf-8")


def test_ollama_provider_sends_local_structured_vision_request():
    calls = []
    def opener(request, timeout):
        calls.append((request, timeout))
        return _Response({"response": '{"values":{"titles":["Nature reveal"]},"warnings":[]}'})
    provider = OllamaAiProvider(model="qwen2.5vl:3b", _opener=opener)
    engine = AiEngine.offline_default(
        default_provider_id="ollama",
        local_providers=(provider,),
    )

    response = engine.generate(
        "metadata",
        "Return JSON metadata.",
        require_json=True,
        images=("ZmFrZS1pbWFnZQ==",),
    )

    sent = json.loads(calls[0][0].data)
    assert calls[0][1] == 600
    assert calls[0][0].full_url == "http://127.0.0.1:11434/api/generate"
    assert sent["model"] == "qwen2.5vl:3b"
    assert sent["keep_alive"] == "30m"
    assert sent["format"] == "json"
    assert sent["prompt"] == "Return JSON metadata."
    assert sent["images"] == ["ZmFrZS1pbWFnZQ=="]
    assert "messages" not in sent
    assert response.structured_data["values"]["titles"] == ["Nature reveal"]


def test_ollama_provider_rejects_non_loopback_endpoint():
    with pytest.raises(ValueError, match="loopback"):
        OllamaAiProvider(base_url="https://example.test")


def test_non_vision_provider_rejects_images_before_dispatch():
    engine = AiEngine.offline_default()
    with pytest.raises(AiProviderUnavailableError, match="vision"):
        engine.generate("metadata", "prompt", images=("ZmFrZQ==",))


def test_ollama_text_request_keeps_generate_endpoint():
    calls = []
    def opener(request, timeout):
        calls.append(request)
        return _Response({"response": "ready"})
    provider = OllamaAiProvider(_opener=opener)
    response = provider.complete(__import__(
        "app.application.ai_engine", fromlist=["AiRequest"]
    ).AiRequest("text", "hello"))
    assert calls[0].full_url.endswith("/api/generate")
    sent = json.loads(calls[0].data)
    assert sent["prompt"] == "hello"
    assert sent["model"] == "qwen2.5:1.5b"
    assert response.text == "ready"


def test_ollama_provider_uses_separate_vision_and_text_models():
    calls = []
    def opener(request, timeout):
        calls.append(json.loads(request.data))
        return _Response({"response": "ready"})

    provider = OllamaAiProvider(
        model="moondream:latest", text_model="qwen2.5:1.5b", _opener=opener
    )
    request_type = __import__(
        "app.application.ai_engine", fromlist=["AiRequest"]
    ).AiRequest

    provider.complete(request_type("vision", "describe", images=("ZmFrZQ==",)))
    provider.complete(request_type("title", "write a title"))

    assert [call["model"] for call in calls] == [
        "moondream:latest", "qwen2.5:1.5b"
    ]


def test_ollama_provider_preserves_bounded_local_http_error_detail():
    def opener(request, timeout):
        raise HTTPError(
            request.full_url,
            400,
            "Bad Request",
            {},
            io.BytesIO(b'{"error":"this model does not support chat"}'),
        )

    provider = OllamaAiProvider(_opener=opener)

    with pytest.raises(
        AiProviderUnavailableError,
        match="this model does not support chat",
    ):
        provider.complete(__import__(
            "app.application.ai_engine", fromlist=["AiRequest"]
        ).AiRequest("vision", "describe", images=("ZmFrZQ==",)))
