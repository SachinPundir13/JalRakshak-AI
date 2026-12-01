from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


JurisdictionLevel = Literal["state", "district", "municipality", "ward"]


class JurisdictionCreate(BaseModel):
    code: str = Field(min_length=2, max_length=100, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    name: str = Field(min_length=2, max_length=160)
    level: JurisdictionLevel
    parent_id: UUID | None = None


class JurisdictionRead(BaseModel):
    id: UUID
    code: str
    name: str
    level: str
    parent_id: UUID | None
    is_active: bool


class JurisdictionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    parent_id: UUID | None = None
    is_active: bool | None = None


class DepartmentCreate(BaseModel):
    code: str = Field(min_length=2, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    name: str = Field(min_length=2, max_length=180)
    jurisdiction_ids: list[UUID] = Field(min_length=1)


class DepartmentRead(BaseModel):
    id: UUID
    code: str
    name: str
    is_active: bool
    jurisdiction_ids: list[UUID]


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    jurisdiction_ids: list[UUID] | None = Field(default=None, min_length=1)
    is_active: bool | None = None


class JurisdictionMembershipUpdate(BaseModel):
    jurisdiction_ids: list[UUID] = Field(min_length=1)
    primary_jurisdiction_id: UUID


class InfrastructureAssetCreate(BaseModel):
    asset_code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=180)
    asset_type: str = Field(min_length=2, max_length=60)
    address: str = Field(min_length=3, max_length=300)
    jurisdiction_id: UUID
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    status: str = Field(default="operational", max_length=40)

    @model_validator(mode="after")
    def coordinates_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be supplied together")
        return self


class InfrastructureAssetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    asset_type: str | None = Field(default=None, min_length=2, max_length=60)
    address: str | None = Field(default=None, min_length=3, max_length=300)
    jurisdiction_id: UUID | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    status: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def coordinates_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be supplied together")
        return self


class InfrastructureAssetRead(BaseModel):
    id: UUID
    asset_code: str
    name: str
    asset_type: str
    address: str
    jurisdiction_id: UUID | None
    jurisdiction: str
    latitude: float | None
    longitude: float | None
    status: str
    is_synthetic: bool
