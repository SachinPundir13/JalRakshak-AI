"""Persist collection-bound dataset ZIP imports and private image metadata.

Revision ID: 0008_dataset_imports
Revises: 0007_dataset_collections
Downgrade deletes import summaries and image metadata; back up records/files first.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0008_dataset_imports"
down_revision = "0007_dataset_collections"
branch_labels = None
depends_on = None


def _tables():
    return set(inspect(op.get_bind()).get_table_names())


def _indexes(table):
    return {item["name"] for item in inspect(op.get_bind()).get_indexes(table)}


def _unique_names(table):
    inspector = inspect(op.get_bind())
    names = {item.get("name") for item in inspector.get_unique_constraints(table)}
    names.update(item["name"] for item in inspector.get_indexes(table) if item.get("unique"))
    return names


def _drop_collection_scope_uniqueness_if_standalone():
    """Drop the compatibility index only when it is not owned by a constraint.

    Fresh installs may get this named uniqueness from the current model
    metadata in 0001 as a UniqueConstraint. Older 0007 schemas lack that
    constraint, so 0008 adds it as a standalone unique index instead.
    PostgreSQL will not drop a constraint-owned index with DROP INDEX.
    """
    inspector = inspect(op.get_bind())
    if "dataset_collections" not in set(inspector.get_table_names()):
        return

    constraint_names = {
        item.get("name") for item in inspector.get_unique_constraints("dataset_collections")
    }
    if "uq_dataset_collections_id_scope" in constraint_names:
        return

    for index in inspector.get_indexes("dataset_collections"):
        if index["name"] == "uq_dataset_collections_id_scope":
            # Some dialects also expose constraint-backed indexes through
            # get_indexes(). Preserve those even if constraint reflection is
            # incomplete.
            if index.get("duplicates_constraint"):
                return
            op.drop_index("uq_dataset_collections_id_scope", table_name="dataset_collections")
            return


def upgrade():
    if "dataset_collections" not in _tables():
        raise RuntimeError("0007_dataset_collections must be applied before dataset imports")
    if "uq_dataset_collections_id_scope" not in _unique_names("dataset_collections"):
        op.create_index("uq_dataset_collections_id_scope", "dataset_collections",
                        ["id", "department_id", "jurisdiction_id"], unique=True)

    if "dataset_imports" not in _tables():
        op.create_table(
            "dataset_imports",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("collection_id", sa.Uuid(), nullable=False),
            sa.Column("department_id", sa.Uuid(), nullable=False),
            sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
            sa.Column("uploaded_by_id", sa.Uuid(), nullable=False),
            sa.Column("dataset_version", sa.String(length=64), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("submitted_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("accepted_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("rejected_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("duplicate_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("summary", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint("status IN ('PROCESSING','COMPLETED','FAILED')", name="ck_dataset_imports_status"),
            sa.CheckConstraint("submitted_count >= 0 AND accepted_count >= 0 AND rejected_count >= 0 AND duplicate_count >= 0", name="ck_dataset_imports_counts_nonnegative"),
            sa.ForeignKeyConstraint(["collection_id"], ["dataset_collections.id"], name="fk_dataset_imports_collection_id", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"], name="fk_dataset_imports_uploaded_by", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_dataset_imports_department", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], name="fk_dataset_imports_jurisdiction", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["collection_id", "department_id", "jurisdiction_id"], ["dataset_collections.id", "dataset_collections.department_id", "dataset_collections.jurisdiction_id"], name="fk_dataset_imports_collection_scope", ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("id", "collection_id", "department_id", "jurisdiction_id", name="uq_dataset_imports_id_scope"),
        )
    for name, columns in (
        ("ix_dataset_imports_collection_id", ["collection_id"]),
        ("ix_dataset_imports_department_id", ["department_id"]),
        ("ix_dataset_imports_jurisdiction_id", ["jurisdiction_id"]),
        ("ix_dataset_imports_uploaded_by_id", ["uploaded_by_id"]),
        ("ix_dataset_imports_collection_created", ["collection_id", "created_at"]),
    ):
        if name not in _indexes("dataset_imports"):
            op.create_index(name, "dataset_imports", columns)

    if "dataset_images" not in _tables():
        op.create_table(
            "dataset_images",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("import_id", sa.Uuid(), nullable=False),
            sa.Column("collection_id", sa.Uuid(), nullable=False),
            sa.Column("department_id", sa.Uuid(), nullable=False),
            sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
            sa.Column("uploaded_by_id", sa.Uuid(), nullable=False),
            sa.Column("storage_key", sa.String(length=500), nullable=False),
            sa.Column("content_sha256", sa.String(length=64), nullable=False),
            sa.Column("perceptual_hash", sa.String(length=16), nullable=False),
            sa.Column("content_type", sa.String(length=50), nullable=False),
            sa.Column("file_size_bytes", sa.Integer(), nullable=False),
            sa.Column("image_width", sa.Integer(), nullable=False),
            sa.Column("image_height", sa.Integer(), nullable=False),
            sa.Column("quality_assessment", sa.JSON(), nullable=False),
            sa.Column("source_organization", sa.String(length=180), nullable=False),
            sa.Column("source_type", sa.String(length=50), nullable=False),
            sa.Column("source_reference", sa.String(length=500), nullable=False),
            sa.Column("source_license", sa.String(length=200), nullable=False),
            sa.Column("permission_reference", sa.String(length=500), nullable=False),
            sa.Column("intended_usage", sa.String(length=500), nullable=False),
            sa.Column("restrictions", sa.JSON(), nullable=False),
            sa.Column("consent_status", sa.String(length=30), nullable=False),
            sa.Column("consent_reference", sa.String(length=500), nullable=True),
            sa.Column("rights_status", sa.String(length=32), nullable=False),
            sa.Column("annotation_status", sa.String(length=20), nullable=False),
            sa.Column("ingestion_status", sa.String(length=20), nullable=False),
            sa.Column("near_duplicate_image_id", sa.Uuid(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("rights_status IN ('PENDING_VERIFICATION','VERIFIED','REJECTED','EXPIRED','REVOKED')", name="ck_dataset_images_rights_status"),
            sa.CheckConstraint("annotation_status IN ('PENDING','IN_PROGRESS','ANNOTATED','VERIFIED','REJECTED')", name="ck_dataset_images_annotation_status"),
            sa.CheckConstraint("ingestion_status = 'ACCEPTED'", name="ck_dataset_images_ingestion_status"),
            sa.CheckConstraint("file_size_bytes > 0 AND image_width > 0 AND image_height > 0", name="ck_dataset_images_dimensions_size"),
            sa.ForeignKeyConstraint(["import_id"], ["dataset_imports.id"], name="fk_dataset_images_import_id", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["collection_id"], ["dataset_collections.id"], name="fk_dataset_images_collection_id", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_dataset_images_department", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], name="fk_dataset_images_jurisdiction", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"], name="fk_dataset_images_uploaded_by", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["import_id", "collection_id", "department_id", "jurisdiction_id"], ["dataset_imports.id", "dataset_imports.collection_id", "dataset_imports.department_id", "dataset_imports.jurisdiction_id"], name="fk_dataset_images_import_scope", ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["near_duplicate_image_id", "collection_id"], ["dataset_images.id", "dataset_images.collection_id"], name="fk_dataset_images_duplicate_same_collection", ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("id", "collection_id", name="uq_dataset_images_id_collection"),
            sa.UniqueConstraint("collection_id", "content_sha256", name="uq_dataset_images_collection_sha256"),
            sa.UniqueConstraint("storage_key", name="uq_dataset_images_storage_key"),
        )
    for name, columns in (
        ("ix_dataset_images_import_id", ["import_id"]),
        ("ix_dataset_images_collection_id", ["collection_id"]),
        ("ix_dataset_images_department_id", ["department_id"]),
        ("ix_dataset_images_jurisdiction_id", ["jurisdiction_id"]),
        ("ix_dataset_images_uploaded_by_id", ["uploaded_by_id"]),
        ("ix_dataset_images_scope_import", ["collection_id", "department_id", "jurisdiction_id", "import_id"]),
    ):
        if name not in _indexes("dataset_images"):
            op.create_index(name, "dataset_images", columns)


def downgrade():
    tables = _tables()
    if "dataset_images" in tables:
        op.drop_table("dataset_images")
    if "dataset_imports" in _tables():
        op.drop_table("dataset_imports")
    _drop_collection_scope_uniqueness_if_standalone()
