"""Future-proof inspection engine contract and serializable metadata."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ModelMetadata:
    model_type: str
    model_name: str | None
    model_version: str | None
    trained_model_available: bool


@dataclass(frozen=True)
class EnginePrediction:
    status: str
    model_type: str
    model_name: str | None
    model_version: str | None
    predicted_category: str | None
    confidence: float | None
    alternative_categories: list[dict[str, Any]]
    explanation: str


class InspectionEngine(ABC):
    @abstractmethod
    def inspect(self, image: bytes, content_type: str | None) -> EnginePrediction:
        """Inspect one validated image; implementations must identify demo mode."""

    @abstractmethod
    def get_model_info(self) -> ModelMetadata:
        """Return safe public metadata without local model paths or credentials."""

    @abstractmethod
    def get_supported_categories(self) -> list[str]:
        """Return stable category identifiers supported by the configured engine."""
