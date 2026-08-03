import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from app.application.ai_engine import AiEngine, AiProviderUnavailableError, AiRequestValidationError
from app.application.ai_providers import AiProvidersController
from app.application.composition import compose_application
from app.gui.ai_providers import AiProvidersPage


def test_offline_engine_registers_known_provider_statuses_without_network_clients():
    engine = AiEngine.offline_default()
    statuses = {status.provider_id: status for status in engine.statuses()}
    assert tuple(statuses) == ("mock", "openai", "gemini", "claude", "grok", "deepseek", "ollama")
    assert statuses["mock"].enabled is True
    assert all(not statuses[provider].enabled for provider in statuses if provider != "mock")


def test_mock_provider_is_deterministic_and_supports_structured_json():
    engine = AiEngine.offline_default()
    first = engine.generate("metadata", "local creative brief", require_json=True)
    second = engine.generate("metadata", "local creative brief", require_json=True)
    assert first == second
    assert first.provider_id == "mock"
    assert first.structured_data == {"feature": "metadata", "suggestion_id": first.text.rsplit(": ", 1)[1]}


def test_default_and_feature_provider_selection_and_capability_lookup():
    engine = AiEngine.offline_default(feature_provider_overrides={"seo": "mock"})
    assert engine.provider_for("metadata").provider_id == "mock"
    assert engine.provider_for("seo").provider_id == "mock"
    assert engine.capabilities_for("mock").structured_json is True
    engine.set_default_provider("ollama")
    assert engine.provider_for("metadata").provider_id == "ollama"


def test_disabled_or_missing_provider_fails_safely_and_offline_state_remains_usable():
    engine = AiEngine.offline_default(default_provider_id="openai")
    with pytest.raises(AiProviderUnavailableError, match="OpenAI is unavailable"):
        engine.generate("metadata", "brief")
    engine.set_default_provider(None)
    with pytest.raises(AiProviderUnavailableError, match="application remains available offline"):
        engine.generate("metadata", "brief")
    with pytest.raises(AiProviderUnavailableError, match="not registered"):
        engine.capabilities_for("unknown")


def test_provider_enablement_is_configurable_but_unconfigured_placeholders_remain_safe():
    engine = AiEngine.offline_default()
    engine.set_provider_enabled("mock", False)
    with pytest.raises(AiProviderUnavailableError, match="Mock is unavailable"):
        engine.generate("metadata", "brief")
    engine.set_provider_enabled("openai", True)
    engine.set_default_provider("openai")
    assert next(status for status in engine.statuses() if status.provider_id == "openai").enabled is True
    with pytest.raises(AiProviderUnavailableError, match="OpenAI is unavailable"):
        engine.generate("metadata", "brief", require_json=True)


def test_request_validation_rejects_invalid_local_options_without_provider_calls():
    engine = AiEngine.offline_default()
    with pytest.raises(AiRequestValidationError):
        engine.generate("metadata", "")
    with pytest.raises(AiRequestValidationError):
        engine.generate("metadata", "brief", temperature=3)
    with pytest.raises(AiRequestValidationError):
        engine.generate("metadata", "brief", max_tokens=0)


def test_composition_injects_one_engine_and_status_controller_without_credentials():
    engine = AiEngine.offline_default()
    container = compose_application(workspace_id="workspace", ai_engine=engine)
    assert container.ai_engine is engine
    assert container.ai_providers is not None
    assert container.ai_providers.state.rows[0].provider == "Mock"
    assert "key" not in " ".join(container.ai_providers.state.rows[0].__dict__)


def test_provider_status_page_is_read_only_and_displays_required_safe_columns():
    application = QApplication.instance() or QApplication([])
    page = AiProvidersPage(AiProvidersController(AiEngine.offline_default()))
    assert page.table.columnCount() == 7
    assert [page.table.horizontalHeaderItem(index).text() for index in range(7)] == [
        "Provider", "Status", "Capabilities", "Configured", "Enabled", "Default", "Connection State"
    ]
    assert page.table.rowCount() == 7
    assert "credentials" in page.message.text().lower()
    page.close()
    application.processEvents()
