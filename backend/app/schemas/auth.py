from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.entities import UserRole


class UserRegister(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9 ()-]{7,20}$")
    password: str = Field(min_length=10, max_length=128)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    full_name: str
    email: EmailStr
    phone: str | None
    role: UserRole
    department: str | None
    jurisdiction: str | None
    department_id: UUID | None = None
    is_active: bool


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=4096)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class FieldWorkerCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9 ()-]{7,20}$")
    password: str = Field(min_length=10, max_length=128)
    employee_code: str = Field(min_length=2, max_length=40)
    zone: str = Field(min_length=2, max_length=160)
    jurisdiction_ids: list[UUID] = Field(default_factory=list)


class DepartmentAdminCreate(UserRegister):
    department_id: UUID | None = None
    jurisdiction_ids: list[UUID] = Field(default_factory=list)


class FieldWorkerRead(UserRead):
    field_worker_id: UUID
    employee_code: str
    zone: str
    availability: str
