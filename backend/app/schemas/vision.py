from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class VisionResult(BaseModel):
    request_id: UUID
    status: Literal["classified", "needs_review", "demo_mode"]
    mode: Literal["torchscript_classifier", "demo"]
    model_type: Literal["torchscript_classifier", "demo"]
    model_name: str | None
    model_version: str | None = None
    predicted_category: str | None
    confidence: float | None = Field(default=None, ge=0, le=1)
    alternative_categories: list[dict[str, Any]] = Field(default_factory=list)
    threshold: float
    image_width: int
    image_height: int
    image_quality: dict[str, Any] | None = None
    inference_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    human_review_required: bool = False
    explanation: str
    disclaimer: str = "This image analysis only concerns visible infrastructure conditions. Ordinary photographs cannot establish water contamination or potability."
