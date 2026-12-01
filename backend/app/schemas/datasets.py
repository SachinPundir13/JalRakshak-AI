from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _trim(value: str) -> str:
    return value.strip()


class DatasetCollectionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    department_id: UUID
    jurisdiction_id: UUID

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        value = _trim(value)
        if not value:
            raise ValueError("Collection name cannot be blank")
        return value

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        return value.strip() if value else value


class DatasetCollectionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    status: Literal["active", "archived"] | None = None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = _trim(value)
        if not value:
            raise ValueError("Collection name cannot be blank")
        return value

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        return value.strip() if value else value


class DatasetCollectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    department_id: UUID
    department_name: str
    jurisdiction_id: UUID
    jurisdiction_name: str
    created_by_id: UUID
    status: Literal["active", "archived"]
    created_at: datetime
    updated_at: datetime


class DatasetImportRead(BaseModel):
    id: UUID
    collection_id: UUID
    uploaded_by_id: UUID
    dataset_version: str | None
    status: Literal["PROCESSING", "COMPLETED", "FAILED"]
    submitted_count: int
    accepted_count: int
    rejected_count: int
    duplicate_count: int
    summary: dict
    created_at: datetime
    completed_at: datetime | None


class DatasetImageRead(BaseModel):
    id: UUID
    import_id: UUID
    collection_id: UUID
    content_sha256: str
    content_type: str
    file_size_bytes: int
    image_width: int
    image_height: int
    quality_assessment: dict
    source_organization: str
    source_type: str
    source_reference: str
    source_license: str
    permission_reference: str
    intended_usage: str
    restrictions: list[str]
    consent_status: str
    consent_reference: str | None
    rights_status: str
    annotation_status: str
    ingestion_status: str
    near_duplicate_image_id: UUID | None
    created_at: datetime


DatasetCategory = Literal[
    "LEAKAGE", "PIPE_DAMAGE", "TAP_DAMAGE", "TANK_OVERFLOW", "TANK_DAMAGE",
    "CORROSION", "VALVE_DAMAGE", "OTHER_DAMAGE", "UNCERTAIN",
]


class DatasetRightsDecision(BaseModel):
    action: Literal["verify", "reject", "expire", "revoke"]
    evidence_reference: str = Field(min_length=2, max_length=500)
    consent_reference: str | None = Field(default=None, max_length=500)
    reason: str = Field(min_length=5, max_length=2000)


class DatasetAnnotationTaskCreate(BaseModel):
    image_id: UUID
    annotator_id: UUID


class DatasetAnnotationSubmission(BaseModel):
    category_id: DatasetCategory
    notes: str = Field(min_length=5, max_length=5000)


class DatasetAnnotationDecision(BaseModel):
    action: Literal["verify", "reject", "disagree"]
    category_id: DatasetCategory | None = None
    reason: str = Field(min_length=5, max_length=2000)


class DatasetAdjudication(BaseModel):
    category_id: DatasetCategory
    reason: str = Field(min_length=10, max_length=2000)


class DatasetReleaseCreate(BaseModel):
    version: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class DatasetReleaseDecision(BaseModel):
    action: Literal["approve", "reject"]
    reason: str = Field(min_length=5, max_length=2000)
