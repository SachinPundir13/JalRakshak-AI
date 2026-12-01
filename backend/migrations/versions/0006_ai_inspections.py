"""Persist AI inspection runs and human review history.

Revision ID: 0006_ai_inspections
Revises: 0005_auth_security
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0006_ai_inspections"
down_revision = "0005_auth_security"
branch_labels = None
depends_on = None


def _table_names() -> set[str]:
    return set(inspect(op.get_bind()).get_table_names())


def _index_names(table_name: str) -> set[str]:
    return {index["name"] for index in inspect(op.get_bind()).get_indexes(table_name)}


def _unique_names(table_name: str) -> set[str]:
    inspector = inspect(op.get_bind())
    names = {item["name"] for item in inspector.get_unique_constraints(table_name) if item.get("name")}
    names.update(item["name"] for item in inspector.get_indexes(table_name) if item.get("unique"))
    return names


def upgrade() -> None:
    # 0001_initial historically calls current Base.metadata.create_all(). On an
    # empty database it may already create these current tables; keep this
    # additive revision safe both for that path and existing 0005 databases.
    tables = _table_names()
    if "complaint_images" in tables and "uq_complaint_images_id_complaint" not in _unique_names("complaint_images") and "ix_complaint_images_id_complaint_unique" not in _index_names("complaint_images"):
        # Existing databases need a unique composite target for the inspection
        # image/complaint FK. Image IDs already uniquely identify rows, so this
        # additive index does not rewrite data.
        op.create_index("ix_complaint_images_id_complaint_unique", "complaint_images", ["id", "complaint_id"], unique=True)
    if "ai_inspections" not in tables:
        op.create_table(
            "ai_inspections",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("complaint_id", sa.Uuid(), nullable=False),
            sa.Column("image_id", sa.Uuid(), nullable=False),
            sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
            sa.Column("requested_by_id", sa.Uuid(), nullable=False),
            sa.Column("model_type", sa.String(length=40), nullable=False),
            sa.Column("model_name", sa.String(length=160), nullable=True),
            sa.Column("model_version", sa.String(length=100), nullable=True),
            sa.Column("predicted_category", sa.String(length=50), nullable=True),
            sa.Column("confidence", sa.Float(), nullable=True),
            sa.Column("alternative_categories", sa.JSON(), nullable=False),
            sa.Column("prediction_payload", sa.JSON(), nullable=False),
            sa.Column("processing_status", sa.String(length=30), nullable=False, server_default="completed"),
            sa.Column("review_status", sa.String(length=20), nullable=False, server_default="pending"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("confidence IS NULL OR confidence BETWEEN 0 AND 1", name="ck_ai_inspections_confidence_range"),
            sa.CheckConstraint("model_type IN ('demo', 'torchscript_classifier')", name="ck_ai_inspections_model_type"),
            sa.CheckConstraint("model_type != 'demo' OR (predicted_category IS NULL AND confidence IS NULL)", name="ck_ai_inspections_demo_has_no_prediction"),
            sa.CheckConstraint("processing_status IN ('completed', 'failed')", name="ck_ai_inspections_processing_status"),
            sa.CheckConstraint("review_status IN ('pending', 'confirmed', 'rejected', 'uncertain', 'not_applicable')", name="ck_ai_inspections_review_status"),
            sa.ForeignKeyConstraint(["complaint_id", "jurisdiction_id"], ["complaints.id", "complaints.jurisdiction_id"], name="fk_ai_inspections_complaint_jurisdiction", ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["image_id", "complaint_id"], ["complaint_images.id", "complaint_images.complaint_id"], name="fk_ai_inspections_image_complaint", ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], name="fk_ai_inspections_jurisdiction", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["requested_by_id"], ["users.id"], name="fk_ai_inspections_requested_by", ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
        )
    if "ai_inspection_reviews" not in _table_names():
        op.create_table(
            "ai_inspection_reviews",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("inspection_id", sa.Uuid(), nullable=False),
            sa.Column("reviewer_id", sa.Uuid(), nullable=False),
            sa.Column("review_status", sa.String(length=20), nullable=False),
            sa.Column("confirmed_category", sa.String(length=50), nullable=True),
            sa.Column("reviewer_notes", sa.Text(), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("review_status IN ('confirmed', 'rejected', 'uncertain')", name="ck_ai_inspection_reviews_status"),
            sa.ForeignKeyConstraint(["inspection_id"], ["ai_inspections.id"], name="fk_ai_inspection_reviews_inspection", ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], name="fk_ai_inspection_reviews_reviewer", ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
        )

    tables = _table_names()
    expected = {
        "ai_inspections": ["ix_ai_inspections_scope_review_created", "ix_ai_inspections_complaint_created", "ix_ai_inspections_created_at", "ix_ai_inspections_image_id"],
        "ai_inspection_reviews": ["ix_ai_inspection_reviews_inspection_reviewed", "ix_ai_inspection_reviews_inspection_id", "ix_ai_inspection_reviews_reviewer_id"],
    }
    for table, indexes in expected.items():
        if table not in tables:
            continue
        present = _index_names(table)
        for index in indexes:
            if index in present:
                continue
            if index == "ix_ai_inspections_scope_review_created":
                columns = ["jurisdiction_id", "review_status", "created_at"]
            elif index == "ix_ai_inspections_complaint_created":
                columns = ["complaint_id", "created_at"]
            elif index == "ix_ai_inspections_created_at":
                columns = ["created_at"]
            elif index == "ix_ai_inspections_image_id":
                columns = ["image_id"]
            elif index == "ix_ai_inspection_reviews_inspection_reviewed":
                columns = ["inspection_id", "reviewed_at"]
            else:
                columns = ["inspection_id"] if index.endswith("inspection_id") else ["reviewer_id"]
            op.create_index(index, table, columns, unique=False)


def downgrade() -> None:
    # Review and inspection history is phase data and is removed by downgrade.
    tables = _table_names()
    if "ai_inspection_reviews" in tables:
        op.drop_table("ai_inspection_reviews")
    if "ai_inspections" in _table_names():
        op.drop_table("ai_inspections")
    if "complaint_images" in _table_names() and "ix_complaint_images_id_complaint_unique" in _index_names("complaint_images"):
        op.drop_index("ix_complaint_images_id_complaint_unique", table_name="complaint_images")
