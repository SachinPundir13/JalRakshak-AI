"""Add indexed PostGIS coordinates and synthetic-data flags for map features.

Revision ID: 0002_postgis_gis
Revises: 0001_initial
Create Date: 2026-11-18
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect, text

from app.db_types import SpatialPoint

revision = "0002_postgis_gis"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _columns(table: str) -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns(table)}


def _indexes(table: str) -> set[str]:
    return {index["name"] for index in inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    complaint_columns = _columns("complaints")
    if "area" not in complaint_columns:
        op.add_column("complaints", sa.Column("area", sa.String(160), nullable=True))
    if "location_geom" not in complaint_columns:
        op.add_column("complaints", sa.Column("location_geom", SpatialPoint(), nullable=True))
    if "is_synthetic" not in complaint_columns:
        op.add_column("complaints", sa.Column("is_synthetic", sa.Boolean(), server_default=sa.false(), nullable=False))

    asset_columns = _columns("infrastructure_assets")
    if "location_geom" not in asset_columns:
        op.add_column("infrastructure_assets", sa.Column("location_geom", SpatialPoint(), nullable=True))
    if "is_synthetic" not in asset_columns:
        op.add_column("infrastructure_assets", sa.Column("is_synthetic", sa.Boolean(), server_default=sa.false(), nullable=False))

    maintenance_columns = _columns("maintenance_records")
    if "is_synthetic" not in maintenance_columns:
        op.add_column("maintenance_records", sa.Column("is_synthetic", sa.Boolean(), server_default=sa.false(), nullable=False))

    if bind.dialect.name == "postgresql":
        if "ix_complaints_location_geom" not in _indexes("complaints"):
            op.create_index("ix_complaints_location_geom", "complaints", ["location_geom"], postgresql_using="gist")
        if "ix_assets_location_geom" not in _indexes("infrastructure_assets"):
            op.create_index("ix_assets_location_geom", "infrastructure_assets", ["location_geom"], postgresql_using="gist")
        op.execute(text("UPDATE complaints SET location_geom = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326) WHERE location_geom IS NULL AND longitude IS NOT NULL AND latitude IS NOT NULL"))
        op.execute(text("UPDATE infrastructure_assets SET location_geom = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326) WHERE location_geom IS NULL AND longitude IS NOT NULL AND latitude IS NOT NULL"))
    else:
        if "ix_complaints_location_geom" not in _indexes("complaints"):
            op.create_index("ix_complaints_location_geom", "complaints", ["location_geom"])
        if "ix_assets_location_geom" not in _indexes("infrastructure_assets"):
            op.create_index("ix_assets_location_geom", "infrastructure_assets", ["location_geom"])


def downgrade() -> None:
    # Upgrade is conditional: some installations may have had these objects
    # before the revision ran. Alembic stores no per-installation ownership
    # record, so dropping them could destroy pre-existing data/schema.
    raise RuntimeError(
        "Downgrade through 0002_postgis_gis is intentionally unsupported because its conditional upgrade cannot distinguish pre-existing GIS columns. Restore a verified backup instead."
    )
