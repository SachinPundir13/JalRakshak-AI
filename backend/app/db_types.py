"""Database types that use PostGIS in PostgreSQL and plain text in SQLite tests."""
from sqlalchemy.types import String, TypeDecorator


class SpatialPoint(TypeDecorator):
    impl = String
    cache_ok = True
    # Mirror the PostgreSQL Geometry setting on the decorator itself. The
    # GeoAlchemy2 after_create hook reads this attribute before checking the
    # dialect-specific implementation.
    spatial_index = False

    def load_dialect_impl(self, dialect):
        # GeoAlchemy2 0.21's PostgreSQL check_management() calls its generic
        # spatial-type probe without a dialect while checking whether a
        # TypeDecorator wraps Raster. That probe must resolve to the ordinary
        # fallback type; real SQL compilation always supplies a dialect.
        if dialect is None:
            return String(80)
        if dialect.name == "postgresql":
            from geoalchemy2 import Geometry

            return dialect.type_descriptor(Geometry(geometry_type="POINT", srid=4326, spatial_index=False))
        return dialect.type_descriptor(String(80))

    def process_bind_param(self, value, dialect):
        if value is None or dialect.name != "postgresql":
            return value
        from geoalchemy2.elements import WKTElement

        return WKTElement(value, srid=4326)
