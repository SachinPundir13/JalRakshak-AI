from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from app.api.v1.gis import _postgis_nearby_expressions
from app.models.entities import Assignment, Complaint, InfrastructureAsset


def test_nearby_query_compiles_to_postgis_geography_distance_and_indexable_bounds():
    origin, feature, envelope, distance = _postgis_nearby_expressions(Complaint, 28.6, 77.2, 1250)
    statement = select(Complaint.id, distance.label("distance_m")).where(
        func.ST_DWithin(feature, origin, 1250),
        func.ST_Intersects(Complaint.location_geom, envelope),
    ).order_by(distance)
    compiled = str(statement.compile(dialect=postgresql.dialect()))
    assert "ST_DWithin" in compiled
    assert "geography(POINT,4326)" in compiled
    assert "ST_Intersects" in compiled and "ST_MakeEnvelope" in compiled


def test_postgresql_schema_compiles_geometry_gist_and_composite_ownership_constraints():
    dialect = postgresql.dialect()
    complaint_ddl = str(CreateTable(Complaint.__table__).compile(dialect=dialect))
    assignment_ddl = str(CreateTable(Assignment.__table__).compile(dialect=dialect))
    assert "geometry(POINT,4326)" in complaint_ddl
    assert "ck_complaints_coordinate_pair" in complaint_ddl
    assert "fk_assignments_complaint_jurisdiction" in assignment_ddl
    assert "fk_assignments_worker_user" in assignment_ddl
    for table in (Complaint.__table__, InfrastructureAsset.__table__):
        spatial_index = next(index for index in table.indexes if index.name in {"ix_complaints_location_geom", "ix_assets_location_geom"})
        index_ddl = str(CreateIndex(spatial_index).compile(dialect=dialect))
        assert "using gist" in index_ddl.lower()
