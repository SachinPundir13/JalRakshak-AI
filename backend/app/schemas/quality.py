from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class QualityCreate(BaseModel):
    jurisdiction: str | None = Field(default=None, min_length=2, max_length=160)
    jurisdiction_id: UUID | None = None
    location: str = Field(min_length=3, max_length=300)
    asset_id: UUID | None = None
    ph: float | None = Field(default=None, ge=0, le=14)
    turbidity_ntu: float | None = Field(default=None, ge=0, le=10000)
    chlorine_mg_l: float | None = Field(default=None, ge=0, le=1000)
    tds_mg_l: float | None = Field(default=None, ge=0, le=100000)
    source: str = Field(default="manual", max_length=80)
    notes: str | None = Field(default=None, max_length=3000)


class QualityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    asset_id: UUID | None
    recorded_by_id: UUID
    jurisdiction: str
    jurisdiction_id: UUID | None = None
    location: str
    ph: float | None
    turbidity_ntu: float | None
    chlorine_mg_l: float | None
    tds_mg_l: float | None
    source: str
    notes: str | None
    sampled_at: datetime


class MaintenanceCreate(BaseModel):
    asset_id: UUID
    complaint_id: UUID | None = None
    summary: str = Field(min_length=5, max_length=300)
    details: str | None = Field(default=None, max_length=5000)


class MaintenanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    asset_id: UUID
    complaint_id: UUID | None
    performed_by_id: UUID
    jurisdiction_id: UUID | None = None
    summary: str
    details: str | None
    performed_at: datetime
