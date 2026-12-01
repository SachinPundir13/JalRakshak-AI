from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ai.inspection.taxonomy import BY_ID


class InspectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    complaint_id: UUID
    image_id: UUID
    model_type: Literal["demo", "torchscript_classifier"]
    model_name: str | None
    model_version: str | None
    predicted_category: str | None
    confidence: float | None
    alternative_categories: list[dict[str, Any]]
    prediction_payload: dict[str, Any]
    processing_status: str
    review_status: str
    created_at: datetime
    inference_timestamp: datetime | None = None
    human_review_required: bool = True


class InspectionReviewCreate(BaseModel):
    review_status: Literal["confirmed", "rejected", "uncertain"]
    confirmed_category: str | None = None
    reviewer_notes: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def validate_review_category(self):
        if self.review_status == "confirmed" and not self.confirmed_category:
            raise ValueError("A confirmed human category is required")
        if self.confirmed_category and self.confirmed_category not in BY_ID:
            raise ValueError("confirmed_category must use a registered taxonomy identifier")
        if self.review_status == "uncertain":
            self.confirmed_category = "UNCERTAIN"
        return self


class InspectionReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    inspection_id: UUID
    reviewer_id: UUID
    review_status: str
    confirmed_category: str | None
    reviewer_notes: str | None
    reviewed_at: datetime


class InspectionQueueItem(InspectionRead):
    public_id: str
    complaint_title: str
    category_description: str | None
    image_url: str
    image_quality: dict[str, Any] | None = None
    reviews: list[InspectionReviewRead] = Field(default_factory=list)


class InspectionAnalytics(BaseModel):
    total_inspections: int
    pending_reviews: int
    confirmed_reviews: int
    rejected_reviews: int
    uncertain_reviews: int
    demo_inspections: int
    model_inspections: int
    category_distribution: list[dict[str, Any]]
    review_distribution_by_model_type: list[dict[str, Any]]


class InspectionCreateResponse(InspectionRead):
    image_quality: dict[str, Any] | None = None
