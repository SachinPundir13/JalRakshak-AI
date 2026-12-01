from types import SimpleNamespace

from geoalchemy2 import Geometry
from geoalchemy2.admin.dialects.common import _check_spatial_type
from geoalchemy2.admin.dialects.postgresql import check_management
from sqlalchemy import Column, Index, MetaData, String, Table
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.schema import CreateIndex, CreateTable

from app.db_types import SpatialPoint
from app.models import Complaint, InfrastructureAsset


SPATIAL_MODELS = (
    (Complaint, "ix_complaints_location_geom"),
    (InfrastructureAsset, "ix_assets_location_geom"),
)


def test_spatial_point_compiles_to_postgresql_geometry_and_sqlite_string():
    pg_type = SpatialPoint().compile(dialect=postgresql.dialect())
    sqlite_type = SpatialPoint().compile(dialect=sqlite.dialect())

    assert pg_type == "geometry(POINT,4326)"
    assert isinstance(SpatialPoint().load_dialect_impl(sqlite.dialect()), String)
    assert sqlite_type == "VARCHAR(80)"


def test_geoalchemy_management_probe_without_dialect_is_safe():
    column = Column("location_geom", SpatialPoint(), nullable=True)

    assert _check_spatial_type(column.type, Geometry, postgresql.dialect())
    assert not _check_spatial_type(column.type, Geometry)
    assert check_management(column) is False


def test_geoalchemy_postgresql_table_listeners_handle_spatialpoint():
    metadata = MetaData()
    table = Table(
        "spatial_point_listener_probe",
        metadata,
        Column("location_geom", SpatialPoint(), nullable=True),
        Index("ix_spatial_point_listener_probe_geom", "location_geom", postgresql_using="gist"),
    )
    bind = SimpleNamespace(dialect=postgresql.dialect())

    table.dispatch.before_create(table, bind, checkfirst=False)
    assert "_saved_columns" in table.info
    table.dispatch.after_create(table, bind, checkfirst=False)
    assert "_saved_columns" not in table.info
    assert table.c.location_geom.nullable


def test_both_spatial_model_tables_compile_geometry_and_explicit_gist_indexes():
    dialect = postgresql.dialect()

    for model, expected_index_name in SPATIAL_MODELS:
        table = model.__table__
        geometry_column = table.c.location_geom
        create_table_ddl = str(CreateTable(table).compile(dialect=dialect))
        spatial_index = next(index for index in table.indexes if index.name == expected_index_name)
        create_index_ddl = str(CreateIndex(spatial_index).compile(dialect=dialect))

        assert geometry_column.nullable
        assert "location_geom geometry(POINT,4326)" in create_table_ddl
        assert f"CREATE INDEX {expected_index_name}" in create_index_ddl
        assert "using gist" in create_index_ddl.lower()
