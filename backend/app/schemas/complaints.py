from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.entities import ComplaintStatus, Priority
from app.schemas.image_quality import ImageQualityRead


class ComplaintCreate(BaseModel):
    title: str = Field(min_length=5, max_length=180)
    description: str = Field(min_length=10, max_length=10000)
    category: str = Field(min_length=2, max_length=50)
    priority: Priority = Priority.MEDIUM
    address: str = Field(min_length=4, max_length=300)
    area: str | None = Field(default=None, max_length=160)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def coordinates_together(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be supplied together")
        return self


class ComplaintStatusUpdate(BaseModel):
    status: ComplaintStatus
    notes: str | None = Field(default=None, max_length=5000)


class ComplaintRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    public_id: str
    reporter_id: UUID
    title: str
    description: str
    category: str
    priority: Priority
    status: ComplaintStatus
    address: str
    latitude: float | None
    longitude: float | None
    area: str | None
    jurisdiction: str | None
    jurisdiction_id: UUID | None
    resolution_notes: str | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None


class AssignmentCreate(BaseModel):
    field_worker_id: UUID
    notes: str | None = Field(default=None, max_length=2000)


class ImageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    original_filename: str
    content_type: str
    size_bytes: int
    created_at: datetime
    quality_assessment: ImageQualityRead | None = None
