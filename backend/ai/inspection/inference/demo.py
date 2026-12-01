"""Honest no-model engine. It never emits a category or confidence value."""
from ai.inspection.inference.base import EnginePrediction, InspectionEngine, ModelMetadata
from ai.inspection.taxonomy import supported_category_ids


class DemoInspectionEngine(InspectionEngine):
    def inspect(self, image: bytes, content_type: str | None) -> EnginePrediction:
        return EnginePrediction(
            status="demo_mode",
            model_type="demo",
            model_name=None,
            model_version=None,
            predicted_category=None,
            confidence=None,
            alternative_categories=[],
            explanation="Demonstration only: no trained model inference was performed and no damage category is asserted.",
        )

    def get_model_info(self) -> ModelMetadata:
        return ModelMetadata(model_type="demo", model_name=None, model_version=None, trained_model_available=False)

    def get_supported_categories(self) -> list[str]:
        return supported_category_ids()
