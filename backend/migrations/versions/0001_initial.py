"""Create JalRakshak operational tables.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-18
"""
from alembic import op

from app.db import Base
from app import models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        # SpatialPoint loads Geometry lazily when SQLAlchemy compiles the first
        # spatial column. Import GeoAlchemy2 before create_all dispatches any
        # table events, so its before_create and after_create listeners are
        # both registered for each table. Importing geoalchemy2 also installs
        # those listeners as a package initialization side effect.
        from geoalchemy2 import Geometry  # noqa: F401

        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
