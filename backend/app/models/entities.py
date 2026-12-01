from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, Enum, Float, ForeignKey, ForeignKeyConstraint, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db_types import SpatialPoint
from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserRole(str, enum.Enum):
    CITIZEN = "citizen"
    FIELD_WORKER = "field_worker"
    DEPARTMENT_ADMIN = "department_admin"
    SUPER_ADMIN = "super_admin"


class ComplaintStatus(str, enum.Enum):
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    REJECTED = "rejected"


class Priority(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Jurisdiction(Base):
    __tablename__ = "jurisdictions"
    __table_args__ = (
        UniqueConstraint("parent_id", "name", name="uq_jurisdiction_sibling_name"),
        CheckConstraint("level IN ('state','district','municipality','ward','legacy')", name="ck_jurisdiction_level"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160), index=True)
    level: Mapped[str] = mapped_column(String(24), default="legacy")
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    parent: Mapped["Jurisdiction | None"] = relationship(remote_side="Jurisdiction.id", back_populates="children")
    children: Mapped[list["Jurisdiction"]] = relationship(back_populates="parent")
    user_memberships: Mapped[list["UserJurisdiction"]] = relationship(back_populates="jurisdiction")


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    jurisdiction_links: Mapped[list["DepartmentJurisdiction"]] = relationship(back_populates="department", cascade="all, delete-orphan")


class DepartmentJurisdiction(Base):
    __tablename__ = "department_jurisdictions"
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"), primary_key=True)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="CASCADE"), primary_key=True)
    department: Mapped[Department] = relationship(back_populates="jurisdiction_links")
    jurisdiction: Mapped[Jurisdiction] = relationship()


class DatasetCollection(Base):
    """Department-owned namespace for later authenticated dataset workflows."""
    __tablename__ = "dataset_collections"
    __table_args__ = (
        UniqueConstraint("department_id", "jurisdiction_id", "name", name="uq_dataset_collection_scope_name"),
        UniqueConstraint("id", "department_id", "jurisdiction_id", name="uq_dataset_collections_id_scope"),
        ForeignKeyConstraint(["department_id", "jurisdiction_id"], ["department_jurisdictions.department_id", "department_jurisdictions.jurisdiction_id"], name="fk_dataset_collections_department_jurisdiction", ondelete="RESTRICT"),
        CheckConstraint("status IN ('active','archived')", name="ck_dataset_collections_status"),
        Index("ix_dataset_collections_scope_created", "department_id", "jurisdiction_id", "created_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=False, index=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    department: Mapped[Department] = relationship()
    jurisdiction_record: Mapped[Jurisdiction] = relationship()
    created_by: Mapped[User] = relationship()


class DatasetImport(Base):
    __tablename__ = "dataset_imports"
    __table_args__ = (
        UniqueConstraint("id", "collection_id", "department_id", "jurisdiction_id", name="uq_dataset_imports_id_scope"),
        ForeignKeyConstraint(["collection_id", "department_id", "jurisdiction_id"],
            ["dataset_collections.id", "dataset_collections.department_id", "dataset_collections.jurisdiction_id"],
            name="fk_dataset_imports_collection_scope", ondelete="RESTRICT"),
        CheckConstraint("status IN ('PROCESSING','COMPLETED','FAILED')", name="ck_dataset_imports_status"),
        CheckConstraint("submitted_count >= 0 AND accepted_count >= 0 AND rejected_count >= 0 AND duplicate_count >= 0", name="ck_dataset_imports_counts_nonnegative"),
        Index("ix_dataset_imports_collection_created", "collection_id", "created_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_collections.id", ondelete="RESTRICT"), nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=False)
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    dataset_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PROCESSING")
    submitted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    accepted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    rejected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    collection: Mapped[DatasetCollection] = relationship(foreign_keys=[collection_id])
    uploaded_by: Mapped[User] = relationship()


class DatasetImage(Base):
    __tablename__ = "dataset_images"
    __table_args__ = (
        UniqueConstraint("id", "collection_id", name="uq_dataset_images_id_collection"),
        UniqueConstraint("id", "collection_id", "department_id", "jurisdiction_id", name="uq_dataset_images_id_full_scope"),
        UniqueConstraint("collection_id", "content_sha256", name="uq_dataset_images_collection_sha256"),
        ForeignKeyConstraint(["import_id", "collection_id", "department_id", "jurisdiction_id"],
            ["dataset_imports.id", "dataset_imports.collection_id", "dataset_imports.department_id", "dataset_imports.jurisdiction_id"],
            name="fk_dataset_images_import_scope", ondelete="RESTRICT"),
        ForeignKeyConstraint(["near_duplicate_image_id", "collection_id"],
            ["dataset_images.id", "dataset_images.collection_id"],
            name="fk_dataset_images_duplicate_same_collection", ondelete="RESTRICT"),
        CheckConstraint("rights_status IN ('PENDING_VERIFICATION','VERIFIED','REJECTED','EXPIRED','REVOKED')", name="ck_dataset_images_rights_status"),
        CheckConstraint("annotation_status IN ('PENDING','IN_PROGRESS','ANNOTATED','VERIFIED','REJECTED')", name="ck_dataset_images_annotation_status"),
        CheckConstraint("ingestion_status = 'ACCEPTED'", name="ck_dataset_images_ingestion_status"),
        CheckConstraint("file_size_bytes > 0 AND image_width > 0 AND image_height > 0", name="ck_dataset_images_dimensions_size"),
        Index("ix_dataset_images_scope_import", "collection_id", "department_id", "jurisdiction_id", "import_id"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    import_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_imports.id", ondelete="RESTRICT"), nullable=False)
    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_collections.id", ondelete="RESTRICT"), nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=False)
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    perceptual_hash: Mapped[str] = mapped_column(String(16), nullable=False)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    image_width: Mapped[int] = mapped_column(Integer, nullable=False)
    image_height: Mapped[int] = mapped_column(Integer, nullable=False)
    quality_assessment: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    source_organization: Mapped[str] = mapped_column(String(180), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    source_license: Mapped[str] = mapped_column(String(200), nullable=False)
    permission_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    intended_usage: Mapped[str] = mapped_column(String(500), nullable=False)
    restrictions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    consent_status: Mapped[str] = mapped_column(String(30), nullable=False, default="not_required")
    consent_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    rights_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_VERIFICATION")
    annotation_status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    ingestion_status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACCEPTED")
    near_duplicate_image_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    collection: Mapped[DatasetCollection] = relationship(foreign_keys=[collection_id])
    import_record: Mapped[DatasetImport] = relationship(foreign_keys=[import_id])


class DatasetRightsReview(Base):
    __tablename__ = "dataset_rights_reviews"
    __table_args__ = (
        ForeignKeyConstraint(["image_id", "collection_id", "department_id", "jurisdiction_id"],
            ["dataset_images.id", "dataset_images.collection_id", "dataset_images.department_id", "dataset_images.jurisdiction_id"],
            name="fk_dataset_rights_reviews_image_scope", ondelete="RESTRICT"),
        CheckConstraint("to_status IN ('VERIFIED','REJECTED','EXPIRED','REVOKED')", name="ck_dataset_rights_reviews_status"),
        CheckConstraint("from_status IN ('PENDING_VERIFICATION','VERIFIED','REJECTED','EXPIRED','REVOKED')", name="ck_dataset_rights_reviews_from_status"),
        Index("ix_dataset_rights_reviews_collection_status", "collection_id", "to_status", "reviewed_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    image_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_images.id", ondelete="RESTRICT"), nullable=False)
    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_collections.id", ondelete="RESTRICT"), nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=False)
    reviewer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    from_status: Mapped[str] = mapped_column(String(32), nullable=False)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    consent_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reason: Mapped[str] = mapped_column(String(2000), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class DatasetAnnotationTask(Base):
    __tablename__ = "dataset_annotation_tasks"
    __table_args__ = (
        UniqueConstraint("id", "image_id", "collection_id", "department_id", "jurisdiction_id", name="uq_dataset_annotation_tasks_scope"),
        ForeignKeyConstraint(["image_id", "collection_id", "department_id", "jurisdiction_id"],
            ["dataset_images.id", "dataset_images.collection_id", "dataset_images.department_id", "dataset_images.jurisdiction_id"],
            name="fk_dataset_annotation_tasks_image_scope", ondelete="RESTRICT"),
        CheckConstraint("status IN ('ASSIGNED','SUBMITTED','ADJUDICATION_REQUIRED','COMPLETED','REJECTED')", name="ck_dataset_annotation_tasks_status"),
        Index("ix_dataset_annotation_tasks_collection_status", "collection_id", "status", "created_at"),
        Index("ix_dataset_annotation_tasks_assignee_status", "assigned_annotator_id", "status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    image_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_images.id", ondelete="RESTRICT"), nullable=False)
    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_collections.id", ondelete="RESTRICT"), nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=False)
    assigned_annotator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    assigned_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ASSIGNED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DatasetAnnotation(Base):
    __tablename__ = "dataset_annotations"
    __table_args__ = (
        UniqueConstraint("task_id", name="uq_dataset_annotations_task"),
        UniqueConstraint("id", "image_id", "collection_id", "department_id", "jurisdiction_id", name="uq_dataset_annotations_scope"),
        ForeignKeyConstraint(["task_id", "image_id", "collection_id", "department_id", "jurisdiction_id"],
            ["dataset_annotation_tasks.id", "dataset_annotation_tasks.image_id", "dataset_annotation_tasks.collection_id", "dataset_annotation_tasks.department_id", "dataset_annotation_tasks.jurisdiction_id"],
            name="fk_dataset_annotations_task_scope", ondelete="RESTRICT"),
        CheckConstraint("category_id IN ('LEAKAGE','PIPE_DAMAGE','TAP_DAMAGE','TANK_OVERFLOW','TANK_DAMAGE','CORROSION','VALVE_DAMAGE','OTHER_DAMAGE','UNCERTAIN')", name="ck_dataset_annotations_category"),
        CheckConstraint("status IN ('PENDING_REVIEW','VERIFIED','REJECTED','DISAGREEMENT','ADJUDICATED')", name="ck_dataset_annotations_status"),
        Index("ix_dataset_annotations_collection_status", "collection_id", "status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_annotation_tasks.id", ondelete="RESTRICT"), nullable=False)
    image_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_images.id", ondelete="RESTRICT"), nullable=False)
    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_collections.id", ondelete="RESTRICT"), nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=False)
    annotator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    category_id: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str] = mapped_column(String(5000), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_REVIEW")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class DatasetAnnotationReview(Base):
    __tablename__ = "dataset_annotation_reviews"
    __table_args__ = (
        ForeignKeyConstraint(["annotation_id", "image_id", "collection_id", "department_id", "jurisdiction_id"],
            ["dataset_annotations.id", "dataset_annotations.image_id", "dataset_annotations.collection_id", "dataset_annotations.department_id", "dataset_annotations.jurisdiction_id"],
            name="fk_dataset_annotation_reviews_scope", ondelete="RESTRICT"),
        CheckConstraint("action IN ('SUBMITTED','VERIFIED','REJECTED','DISAGREEMENT','ADJUDICATED')", name="ck_dataset_annotation_reviews_action"),
        CheckConstraint("category_id IS NULL OR category_id IN ('LEAKAGE','PIPE_DAMAGE','TAP_DAMAGE','TANK_OVERFLOW','TANK_DAMAGE','CORROSION','VALVE_DAMAGE','OTHER_DAMAGE','UNCERTAIN')", name="ck_dataset_annotation_reviews_category"),
        Index("ix_dataset_annotation_reviews_annotation_time", "annotation_id", "reviewed_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    annotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_annotations.id", ondelete="RESTRICT"), nullable=False)
    image_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_images.id", ondelete="RESTRICT"), nullable=False)
    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_collections.id", ondelete="RESTRICT"), nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    category_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reason: Mapped[str] = mapped_column(String(2000), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class DatasetRelease(Base):
    __tablename__ = "dataset_releases"
    __table_args__ = (
        UniqueConstraint("collection_id", "version", name="uq_dataset_releases_collection_version"),
        UniqueConstraint("id", "collection_id", "department_id", "jurisdiction_id", name="uq_dataset_releases_scope"),
        ForeignKeyConstraint(["collection_id", "department_id", "jurisdiction_id"],
            ["dataset_collections.id", "dataset_collections.department_id", "dataset_collections.jurisdiction_id"],
            name="fk_dataset_releases_collection_scope", ondelete="RESTRICT"),
        CheckConstraint("status IN ('PENDING_APPROVAL','APPROVED','REJECTED')", name="ck_dataset_releases_status"),
        CheckConstraint("approved_by_id IS NULL OR approved_by_id != created_by_id", name="ck_dataset_releases_independent_approval"),
        CheckConstraint("status != 'APPROVED' OR (approved_by_id IS NOT NULL AND approved_at IS NOT NULL)", name="ck_dataset_releases_approval_metadata"),
        Index("ix_dataset_releases_collection_created", "collection_id", "created_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_collections.id", ondelete="RESTRICT"), nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_APPROVAL")
    manifest: Mapped[dict] = mapped_column(JSON, nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class DatasetExportLog(Base):
    __tablename__ = "dataset_export_logs"
    __table_args__ = (
        ForeignKeyConstraint(["release_id", "collection_id", "department_id", "jurisdiction_id"],
            ["dataset_releases.id", "dataset_releases.collection_id", "dataset_releases.department_id", "dataset_releases.jurisdiction_id"],
            name="fk_dataset_export_logs_release_scope", ondelete="RESTRICT"),
        Index("ix_dataset_export_logs_release_time", "release_id", "created_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    release_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_releases.id", ondelete="RESTRICT"), nullable=False)
    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_collections.id", ondelete="RESTRICT"), nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    archive_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    image_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class UserJurisdiction(Base):
    __tablename__ = "user_jurisdictions"
    __table_args__ = (Index("ix_user_jurisdictions_jurisdiction_user", "jurisdiction_id", "user_id"),)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="CASCADE"), primary_key=True)
    assigned_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    user: Mapped["User"] = relationship(back_populates="jurisdiction_memberships", foreign_keys=[user_id])
    jurisdiction: Mapped[Jurisdiction] = relationship(back_populates="user_memberships")


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role"), default=UserRole.CITIZEN, index=True)
    department: Mapped[str | None] = mapped_column(String(160), nullable=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    jurisdiction: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    complaints: Mapped[list["Complaint"]] = relationship(back_populates="reporter", foreign_keys="Complaint.reporter_id")
    jurisdiction_memberships: Mapped[list[UserJurisdiction]] = relationship(back_populates="user", foreign_keys="UserJurisdiction.user_id", cascade="all, delete-orphan")


class RefreshTokenSession(Base):
    __tablename__ = "refresh_token_sessions"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_refresh_sessions_token_hash"),
        Index("ix_refresh_sessions_family_state", "family_id", "revoked_at", "expires_at"),
    )
    jti: Mapped[str] = mapped_column(String(36), primary_key=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_jti: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuthRateLimitBucket(Base):
    __tablename__ = "auth_rate_limit_buckets"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Complaint(Base):
    __tablename__ = "complaints"
    __table_args__ = (
        UniqueConstraint("id", "jurisdiction_id", name="uq_complaints_id_jurisdiction"),
        CheckConstraint("(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)", name="ck_complaints_coordinate_pair"),
        CheckConstraint("latitude IS NULL OR latitude BETWEEN -90 AND 90", name="ck_complaints_latitude_range"),
        CheckConstraint("longitude IS NULL OR longitude BETWEEN -180 AND 180", name="ck_complaints_longitude_range"),
        Index("ix_complaints_status_created", "status", "created_at"),
        Index("ix_complaints_location_geom", "location_geom", postgresql_using="gist"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    public_id: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    reporter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(50), index=True)
    priority: Mapped[Priority] = mapped_column(Enum(Priority, name="complaint_priority"), default=Priority.MEDIUM, index=True)
    status: Mapped[ComplaintStatus] = mapped_column(Enum(ComplaintStatus, name="complaint_status"), default=ComplaintStatus.SUBMITTED, index=True)
    address: Mapped[str] = mapped_column(String(300))
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    area: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    location_geom: Mapped[str | None] = mapped_column(SpatialPoint(), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    jurisdiction: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=True, index=True)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    reporter: Mapped[User] = relationship(back_populates="complaints", foreign_keys=[reporter_id])
    jurisdiction_record: Mapped[Jurisdiction | None] = relationship(foreign_keys=[jurisdiction_id])
    images: Mapped[list["ComplaintImage"]] = relationship(back_populates="complaint", cascade="all, delete-orphan")
    assignments: Mapped[list["Assignment"]] = relationship(back_populates="complaint", cascade="all, delete-orphan")


class ComplaintImage(Base):
    __tablename__ = "complaint_images"
    __table_args__ = (UniqueConstraint("id", "complaint_id", name="uq_complaint_images_id_complaint"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    storage_key: Mapped[str] = mapped_column(String(500))
    original_filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    complaint: Mapped[Complaint] = relationship(back_populates="images")


class AIInspection(Base):
    __tablename__ = "ai_inspections"
    __table_args__ = (
        ForeignKeyConstraint(["complaint_id", "jurisdiction_id"], ["complaints.id", "complaints.jurisdiction_id"], name="fk_ai_inspections_complaint_jurisdiction", ondelete="CASCADE"),
        ForeignKeyConstraint(["image_id", "complaint_id"], ["complaint_images.id", "complaint_images.complaint_id"], name="fk_ai_inspections_image_complaint", ondelete="CASCADE"),
        CheckConstraint("confidence IS NULL OR confidence BETWEEN 0 AND 1", name="ck_ai_inspections_confidence_range"),
        CheckConstraint("model_type IN ('demo', 'torchscript_classifier')", name="ck_ai_inspections_model_type"),
        CheckConstraint("model_type != 'demo' OR (predicted_category IS NULL AND confidence IS NULL)", name="ck_ai_inspections_demo_has_no_prediction"),
        CheckConstraint("processing_status IN ('completed', 'failed')", name="ck_ai_inspections_processing_status"),
        CheckConstraint("review_status IN ('pending', 'confirmed', 'rejected', 'uncertain', 'not_applicable')", name="ck_ai_inspections_review_status"),
        Index("ix_ai_inspections_scope_review_created", "jurisdiction_id", "review_status", "created_at"),
        Index("ix_ai_inspections_complaint_created", "complaint_id", "created_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    complaint_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    image_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=False)
    requested_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    model_type: Mapped[str] = mapped_column(String(40), nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    predicted_category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    alternative_categories: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    prediction_payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    processing_status: Mapped[str] = mapped_column(String(30), default="completed", nullable=False)
    review_status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    complaint: Mapped[Complaint] = relationship()
    image: Mapped[ComplaintImage] = relationship(overlaps="complaint")
    reviews: Mapped[list["AIInspectionReview"]] = relationship(back_populates="inspection", cascade="all, delete-orphan")


class AIInspectionReview(Base):
    __tablename__ = "ai_inspection_reviews"
    __table_args__ = (
        CheckConstraint("review_status IN ('confirmed', 'rejected', 'uncertain')", name="ck_ai_inspection_reviews_status"),
        Index("ix_ai_inspection_reviews_inspection_reviewed", "inspection_id", "reviewed_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    inspection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ai_inspections.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    review_status: Mapped[str] = mapped_column(String(20), nullable=False)
    confirmed_category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    inspection: Mapped[AIInspection] = relationship(back_populates="reviews")


class FieldWorker(Base):
    __tablename__ = "field_workers"
    __table_args__ = (UniqueConstraint("id", "user_id", name="uq_field_workers_id_user"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    employee_code: Mapped[str] = mapped_column(String(40), unique=True)
    zone: Mapped[str] = mapped_column(String(160), index=True)
    availability: Mapped[str] = mapped_column(String(30), default="available")
    user: Mapped[User] = relationship()
    assignments: Mapped[list["Assignment"]] = relationship(back_populates="worker")


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (
        ForeignKeyConstraint(["complaint_id", "jurisdiction_id"], ["complaints.id", "complaints.jurisdiction_id"], name="fk_assignments_complaint_jurisdiction", ondelete="CASCADE"),
        ForeignKeyConstraint(["field_worker_id", "field_worker_user_id"], ["field_workers.id", "field_workers.user_id"], name="fk_assignments_worker_user", ondelete="RESTRICT"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    complaint_id: Mapped[uuid.UUID] = mapped_column(index=True)
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=True, index=True)
    field_worker_id: Mapped[uuid.UUID] = mapped_column(index=True)
    field_worker_user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    assigned_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    complaint: Mapped[Complaint] = relationship(back_populates="assignments")
    worker: Mapped[FieldWorker] = relationship(back_populates="assignments")


class InfrastructureAsset(Base):
    __tablename__ = "infrastructure_assets"
    __table_args__ = (
        UniqueConstraint("id", "jurisdiction_id", name="uq_assets_id_jurisdiction"),
        CheckConstraint("(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)", name="ck_assets_coordinate_pair"),
        CheckConstraint("latitude IS NULL OR latitude BETWEEN -90 AND 90", name="ck_assets_latitude_range"),
        CheckConstraint("longitude IS NULL OR longitude BETWEEN -180 AND 180", name="ck_assets_longitude_range"),
        Index("ix_assets_location_geom", "location_geom", postgresql_using="gist"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    asset_type: Mapped[str] = mapped_column(String(60), index=True)
    address: Mapped[str] = mapped_column(String(300))
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_geom: Mapped[str | None] = mapped_column(SpatialPoint(), nullable=True)
    jurisdiction: Mapped[str] = mapped_column(String(160), index=True)
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(40), default="operational")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    commissioned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WaterQualityRecord(Base):
    __tablename__ = "water_quality_records"
    __table_args__ = (
        Index("ix_quality_zone_sampled", "jurisdiction", "sampled_at"),
        ForeignKeyConstraint(["asset_id", "jurisdiction_id"], ["infrastructure_assets.id", "infrastructure_assets.jurisdiction_id"], name="fk_quality_asset_jurisdiction", ondelete="RESTRICT"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    recorded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    jurisdiction: Mapped[str] = mapped_column(String(160), index=True)
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=True, index=True)
    location: Mapped[str] = mapped_column(String(300))
    ph: Mapped[float | None] = mapped_column(Float, nullable=True)
    turbidity_ntu: Mapped[float | None] = mapped_column(Float, nullable=True)
    chlorine_mg_l: Mapped[float | None] = mapped_column(Float, nullable=True)
    tds_mg_l: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(80), default="manual")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    sampled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class MaintenanceRecord(Base):
    __tablename__ = "maintenance_records"
    __table_args__ = (
        ForeignKeyConstraint(["asset_id", "jurisdiction_id"], ["infrastructure_assets.id", "infrastructure_assets.jurisdiction_id"], name="fk_maintenance_asset_jurisdiction", ondelete="RESTRICT"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(index=True)
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=True, index=True)
    complaint_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("complaints.id", ondelete="SET NULL"), nullable=True)
    performed_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    summary: Mapped[str] = mapped_column(String(300))
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    complaint_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=True)
    title: Mapped[str] = mapped_column(String(180))
    message: Mapped[str] = mapped_column(String(1000))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(100), index=True)
    entity_type: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
