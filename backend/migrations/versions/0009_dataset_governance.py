"""Add dataset rights, annotation, readiness and release governance records.

Revision ID: 0009_dataset_governance
Revises: 0008_dataset_imports
Downgrade deletes review histories, tasks, annotation records, releases, and export logs.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0009_dataset_governance"
down_revision = "0008_dataset_imports"
branch_labels = None
depends_on = None

_GOVERNANCE_TABLES = {
    "dataset_rights_reviews", "dataset_annotation_tasks", "dataset_annotations",
    "dataset_annotation_reviews", "dataset_releases", "dataset_export_logs",
}
_IMAGE_SCOPE_UNIQUE_NAME = "uq_dataset_images_id_full_scope"


def _ensure_dataset_image_scope_uniqueness() -> None:
    inspector = inspect(op.get_bind())
    indexes = {row["name"] for row in inspector.get_indexes("dataset_images")}
    unique_constraints = {
        row.get("name") for row in inspector.get_unique_constraints("dataset_images")
    }
    if _IMAGE_SCOPE_UNIQUE_NAME not in indexes | unique_constraints:
        op.create_index(
            _IMAGE_SCOPE_UNIQUE_NAME,
            "dataset_images",
            ["id", "collection_id", "department_id", "jurisdiction_id"],
            unique=True,
        )


def _drop_dataset_image_scope_uniqueness_if_standalone() -> None:
    inspector = inspect(op.get_bind())
    if "dataset_images" not in inspector.get_table_names():
        return

    # This revision creates a standalone unique index, never a constraint.
    # A same-named unique constraint can come from the fresh-install 0001
    # metadata baseline; its index belongs to that pre-existing constraint.
    constraints = {
        row.get("name") for row in inspector.get_unique_constraints("dataset_images")
    }
    if _IMAGE_SCOPE_UNIQUE_NAME in constraints:
        return

    for index in inspector.get_indexes("dataset_images"):
        if index["name"] == _IMAGE_SCOPE_UNIQUE_NAME:
            # PostgreSQL may report a constraint-backed index in get_indexes
            # too. Do not drop an index that the constraint owns.
            if index.get("duplicates_constraint"):
                return
            op.drop_index(_IMAGE_SCOPE_UNIQUE_NAME, table_name="dataset_images")
            return


def upgrade():
    existing = _GOVERNANCE_TABLES.intersection(inspect(op.get_bind()).get_table_names())
    if existing:
        if existing != _GOVERNANCE_TABLES:
            raise RuntimeError("Partial dataset governance schema found; inspect and back up before migrating")
        # Fresh databases can have these tables from the legacy 0001 metadata.create_all path.
        # Do not replace or clear those tables during the version step.
        _ensure_dataset_image_scope_uniqueness()
        return
    _ensure_dataset_image_scope_uniqueness()

    op.create_table(
        "dataset_rights_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("image_id", sa.Uuid(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=False),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("evidence_reference", sa.String(500), nullable=False),
        sa.Column("consent_reference", sa.String(500), nullable=True),
        sa.Column("reason", sa.String(2000), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("to_status IN ('VERIFIED','REJECTED','EXPIRED','REVOKED')", name="ck_dataset_rights_reviews_status"),
        sa.CheckConstraint("from_status IN ('PENDING_VERIFICATION','VERIFIED','REJECTED','EXPIRED','REVOKED')", name="ck_dataset_rights_reviews_from_status"),
        sa.ForeignKeyConstraint(["image_id"], ["dataset_images.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["collection_id"], ["dataset_collections.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["image_id", "collection_id", "department_id", "jurisdiction_id"],
            ["dataset_images.id", "dataset_images.collection_id", "dataset_images.department_id", "dataset_images.jurisdiction_id"],
            name="fk_dataset_rights_reviews_image_scope", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_dataset_rights_reviews_collection_status", "dataset_rights_reviews", ["collection_id", "to_status", "reviewed_at"])

    op.create_table(
        "dataset_annotation_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("image_id", sa.Uuid(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_annotator_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_by_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('ASSIGNED','SUBMITTED','ADJUDICATION_REQUIRED','COMPLETED','REJECTED')", name="ck_dataset_annotation_tasks_status"),
        sa.ForeignKeyConstraint(["image_id"], ["dataset_images.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["collection_id"], ["dataset_collections.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["assigned_annotator_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["assigned_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["image_id", "collection_id", "department_id", "jurisdiction_id"],
            ["dataset_images.id", "dataset_images.collection_id", "dataset_images.department_id", "dataset_images.jurisdiction_id"],
            name="fk_dataset_annotation_tasks_image_scope", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "image_id", "collection_id", "department_id", "jurisdiction_id", name="uq_dataset_annotation_tasks_scope"),
    )
    op.create_index("ix_dataset_annotation_tasks_collection_status", "dataset_annotation_tasks", ["collection_id", "status", "created_at"])
    op.create_index("ix_dataset_annotation_tasks_assignee_status", "dataset_annotation_tasks", ["assigned_annotator_id", "status"])

    op.create_table(
        "dataset_annotations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("image_id", sa.Uuid(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
        sa.Column("annotator_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.String(32), nullable=False),
        sa.Column("notes", sa.String(5000), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("category_id IN ('LEAKAGE','PIPE_DAMAGE','TAP_DAMAGE','TANK_OVERFLOW','TANK_DAMAGE','CORROSION','VALVE_DAMAGE','OTHER_DAMAGE','UNCERTAIN')", name="ck_dataset_annotations_category"),
        sa.CheckConstraint("status IN ('PENDING_REVIEW','VERIFIED','REJECTED','DISAGREEMENT','ADJUDICATED')", name="ck_dataset_annotations_status"),
        sa.ForeignKeyConstraint(["task_id"], ["dataset_annotation_tasks.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["image_id"], ["dataset_images.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["collection_id"], ["dataset_collections.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["annotator_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["task_id", "image_id", "collection_id", "department_id", "jurisdiction_id"],
            ["dataset_annotation_tasks.id", "dataset_annotation_tasks.image_id", "dataset_annotation_tasks.collection_id", "dataset_annotation_tasks.department_id", "dataset_annotation_tasks.jurisdiction_id"],
            name="fk_dataset_annotations_task_scope", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", name="uq_dataset_annotations_task"),
        sa.UniqueConstraint("id", "image_id", "collection_id", "department_id", "jurisdiction_id", name="uq_dataset_annotations_scope"),
    )
    op.create_index("ix_dataset_annotations_collection_status", "dataset_annotations", ["collection_id", "status"])

    op.create_table(
        "dataset_annotation_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("annotation_id", sa.Uuid(), nullable=False),
        sa.Column("image_id", sa.Uuid(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("category_id", sa.String(32), nullable=True),
        sa.Column("reason", sa.String(2000), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("action IN ('SUBMITTED','VERIFIED','REJECTED','DISAGREEMENT','ADJUDICATED')", name="ck_dataset_annotation_reviews_action"),
        sa.CheckConstraint("category_id IS NULL OR category_id IN ('LEAKAGE','PIPE_DAMAGE','TAP_DAMAGE','TANK_OVERFLOW','TANK_DAMAGE','CORROSION','VALVE_DAMAGE','OTHER_DAMAGE','UNCERTAIN')", name="ck_dataset_annotation_reviews_category"),
        sa.ForeignKeyConstraint(["annotation_id"], ["dataset_annotations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["image_id"], ["dataset_images.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["collection_id"], ["dataset_collections.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["annotation_id", "image_id", "collection_id", "department_id", "jurisdiction_id"],
            ["dataset_annotations.id", "dataset_annotations.image_id", "dataset_annotations.collection_id", "dataset_annotations.department_id", "dataset_annotations.jurisdiction_id"],
            name="fk_dataset_annotation_reviews_scope", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_dataset_annotation_reviews_annotation_time", "dataset_annotation_reviews", ["annotation_id", "reviewed_at"])

    op.create_table(
        "dataset_releases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("manifest_sha256", sa.String(64), nullable=False),
        sa.Column("approved_by_id", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.String(2000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('PENDING_APPROVAL','APPROVED','REJECTED')", name="ck_dataset_releases_status"),
        sa.CheckConstraint("approved_by_id IS NULL OR approved_by_id != created_by_id", name="ck_dataset_releases_independent_approval"),
        sa.CheckConstraint("status != 'APPROVED' OR (approved_by_id IS NOT NULL AND approved_at IS NOT NULL)", name="ck_dataset_releases_approval_metadata"),
        sa.ForeignKeyConstraint(["collection_id"], ["dataset_collections.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["approved_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["collection_id", "department_id", "jurisdiction_id"],
            ["dataset_collections.id", "dataset_collections.department_id", "dataset_collections.jurisdiction_id"],
            name="fk_dataset_releases_collection_scope", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("collection_id", "version", name="uq_dataset_releases_collection_version"),
        sa.UniqueConstraint("id", "collection_id", "department_id", "jurisdiction_id", name="uq_dataset_releases_scope"),
    )
    op.create_index("ix_dataset_releases_collection_created", "dataset_releases", ["collection_id", "created_at"])

    op.create_table(
        "dataset_export_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("release_id", sa.Uuid(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("manifest_sha256", sa.String(64), nullable=False),
        sa.Column("archive_sha256", sa.String(64), nullable=False),
        sa.Column("image_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["release_id"], ["dataset_releases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["collection_id"], ["dataset_collections.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["release_id", "collection_id", "department_id", "jurisdiction_id"],
            ["dataset_releases.id", "dataset_releases.collection_id", "dataset_releases.department_id", "dataset_releases.jurisdiction_id"],
            name="fk_dataset_export_logs_release_scope", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_dataset_export_logs_release_time", "dataset_export_logs", ["release_id", "created_at"])


def downgrade():
    op.drop_index("ix_dataset_export_logs_release_time", table_name="dataset_export_logs")
    op.drop_table("dataset_export_logs")
    op.drop_index("ix_dataset_releases_collection_created", table_name="dataset_releases")
    op.drop_table("dataset_releases")
    op.drop_index("ix_dataset_annotation_reviews_annotation_time", table_name="dataset_annotation_reviews")
    op.drop_table("dataset_annotation_reviews")
    op.drop_index("ix_dataset_annotations_collection_status", table_name="dataset_annotations")
    op.drop_table("dataset_annotations")
    op.drop_index("ix_dataset_annotation_tasks_assignee_status", table_name="dataset_annotation_tasks")
    op.drop_index("ix_dataset_annotation_tasks_collection_status", table_name="dataset_annotation_tasks")
    op.drop_table("dataset_annotation_tasks")
    op.drop_index("ix_dataset_rights_reviews_collection_status", table_name="dataset_rights_reviews")
    op.drop_table("dataset_rights_reviews")
    _drop_dataset_image_scope_uniqueness_if_standalone()
