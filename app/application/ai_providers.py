"""Qt-free status controller for the AI Providers page."""

from dataclasses import dataclass

from app.application.ai_engine import AiEngine


@dataclass(frozen=True)
class AiProviderRow:
    provider: str
    status: str
    capabilities: str
    configured: str
    enabled: str
    default: str
    connection_state: str


@dataclass(frozen=True)
class AiProvidersState:
    rows: tuple[AiProviderRow, ...]
    message: str


class AiProvidersController:
    """Read-only provider presentation state; never sees credentials."""

    def __init__(self, engine: AiEngine) -> None:
        self._engine = engine
        self._state = AiProvidersState((), "")
        self.refresh()

    @property
    def state(self) -> AiProvidersState:
        return self._state

    def refresh(self) -> AiProvidersState:
        rows = tuple(
            AiProviderRow(
                provider=status.display_name,
                status="Available" if status.enabled and status.configured else "Unavailable",
                capabilities=", ".join(status.capabilities.names()) or "None",
                configured="Yes" if status.configured else "No",
                enabled="Yes" if status.enabled else "No",
                default="Yes" if status.is_default else "No",
                connection_state=status.connection_state,
            )
            for status in self._engine.statuses()
        )
        self._state = AiProvidersState(rows, "AI providers are status-only. No credentials are displayed or edited here.")
        return self._state
