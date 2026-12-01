"""Create jurisdiction-scoped dataset collection namespaces.

Revision ID: 0007_dataset_collections
Revises: 0006_ai_inspections
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0007_dataset_collections"
down_revision = "0006_ai_inspections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    if "dataset_collections" not in set(inspector.get_table_names()):
        op.create_table(
            "dataset_collections",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("name", sa.String(length=160), nullable=False),
            sa.Column("description", sa.String(length=2000), nullable=True),
            sa.Column("department_id", sa.Uuid(), nullable=False),
            sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
            sa.Column("created_by_id", sa.Uuid(), nullable=False),
            sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("status IN ('active','archived')", name="ck_dataset_collections_status"),
            sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["department_id", "jurisdiction_id"], ["department_jurisdictions.department_id", "department_jurisdictions.jurisdiction_id"], name="fk_dataset_collections_department_jurisdiction", ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("department_id", "jurisdiction_id", "name", name="uq_dataset_collection_scope_name"),
        )
    present = {item["name"] for item in inspect(op.get_bind()).get_indexes("dataset_collections")}
    for name, columns in (
        ("ix_dataset_collections_department_id", ["department_id"]),
        ("ix_dataset_collections_jurisdiction_id", ["jurisdiction_id"]),
        ("ix_dataset_collections_created_by_id", ["created_by_id"]),
        ("ix_dataset_collections_scope_created", ["department_id", "jurisdiction_id", "created_at"]),
    ):
        if name not in present:
            op.create_index(name, "dataset_collections", columns, unique=False)


def downgrade() -> None:
    # This table contains collection records and is deliberately removed on downgrade.
    if "dataset_collections" in set(inspect(op.get_bind()).get_table_names()):
        op.drop_table("dataset_collections")
