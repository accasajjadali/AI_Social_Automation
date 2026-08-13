import json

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
    assert calls[0][1] == 120
    assert calls[0][0].full_url == "http://127.0.0.1:11434/api/generate"
    assert sent["model"] == "qwen2.5vl:3b"
    assert sent["format"] == "json"
    assert sent["images"] == ["ZmFrZS1pbWFnZQ=="]
    assert response.structured_data["values"]["titles"] == ["Nature reveal"]


def test_ollama_provider_rejects_non_loopback_endpoint():
    with pytest.raises(ValueError, match="loopback"):
        OllamaAiProvider(base_url="https://example.test")


def test_non_vision_provider_rejects_images_before_dispatch():
    engine = AiEngine.offline_default()
    with pytest.raises(AiProviderUnavailableError, match="vision"):
        engine.generate("metadata", "prompt", images=("ZmFrZQ==",))
