"""Extension point for future niche-specific rules."""
from abc import ABC, abstractmethod
from app.domain.models import ContentAsset


class ContentPlugin(ABC):
    niche: str

    @abstractmethod
    def validate(self, asset: ContentAsset) -> None:
        """Raise ValueError when a niche-specific rule is violated."""
