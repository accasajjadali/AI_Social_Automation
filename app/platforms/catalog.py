"""Platform capability catalog only. No upload implementation is present."""
from pydantic import BaseModel


class PlatformCapability(BaseModel):
    name: str
    uploads_implemented: bool = False
    authentication_implemented: bool = False


class PlatformCatalog:
    def __init__(self, supported_platforms: list[str]) -> None:
        self._items = {name: PlatformCapability(name=name) for name in supported_platforms}

    def require_known(self, platform: str) -> PlatformCapability:
        if platform not in self._items:
            raise ValueError(f"Unsupported platform: {platform}")
        return self._items[platform]
