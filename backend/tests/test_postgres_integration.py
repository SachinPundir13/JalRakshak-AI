"""Opt-in migration and PostGIS runtime test for a disposable PostgreSQL database.

Set POSTGRES_TEST_DATABASE_URL to an empty database whose name ends in `_test`.
The test migrates it to head, exercises spatial DDL/queries, downgrades to the
supported 0002 boundary, inserts legacy-style rows, then upgrades it again.
It leaves the database at head and does not drop the database or schema.
"""
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import create_access_token
from app.db import get_db
from app.main import app


POSTGRES_TEST_DATABASE_URL = os.getenv("POSTGRES_TEST_DATABASE_URL")
POSTGRES_TEST_CONFIRM_DATABASE = os.getenv("POSTGRES_TEST_CONFIRM_DATABASE")


@pytest.mark.skipif(not POSTGRES_TEST_DATABASE_URL, reason="Set POSTGRES_TEST_DATABASE_URL to run disposable PostgreSQL/PostGIS integration tests")
def test_postgres_postgis_empty_upgrade_spatial_integrity_and_legacy_upgrade(monkeypatch):
    assert POSTGRES_TEST_DATABASE_URL is not None
    url = make_url(POSTGRES_TEST_DATABASE_URL)
    if url.get_backend_name() != "postgresql" or not url.database or not url.database.endswith("_test"):
        pytest.fail("POSTGRES_TEST_DATABASE_URL must target a disposable PostgreSQL database with a name ending in '_test'")
    if POSTGRES_TEST_CONFIRM_DATABASE != url.database:
        pytest.fail("Set POSTGRES_TEST_CONFIRM_DATABASE to the exact disposable database name to authorize migration/downgrade testing")
    if url.host not in {"localhost", "127.0.0.1", "::1"} or not url.username or url.query:
        pytest.fail("PostgreSQL integration tests require an explicit local host, user, and a URL without query options")

    engine = create_engine(POSTGRES_TEST_DATABASE_URL, pool_pre_ping=True)
    allowed_initial_tables = {"spatial_ref_sys", "geometry_columns", "geography_columns", "raster_columns", "raster_overviews"}
    existing = set(inspect(engine).get_table_names()) - allowed_initial_tables
    if existing:
        engine.dispose()
        pytest.fail(f"PostgreSQL integration database must be empty; found tables: {sorted(existing)}")
    with engine.connect() as connection:
        if connection.scalar(text("SELECT current_database()")) != url.database:
            pytest.fail("Connected database does not match POSTGRES_TEST_DATABASE_URL")
        if connection.scalar(text("SELECT current_schema()")) != "public" or connection.scalar(text("SELECT current_schemas(false)")) != ["public"]:
            pytest.fail("Integration test requires the isolated public schema search path")
    engine.dispose()

    monkeypatch.setattr(settings, "database_url", POSTGRES_TEST_DATABASE_URL)
    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "migrations"))
    command.upgrade(config, "head")

    engine = create_engine(POSTGRES_TEST_DATABASE_URL, pool_pre_ping=True)
    reporter_id, complaint_id, jurisdiction_id = uuid4(), uuid4(), uuid4()
    other_reporter_id, other_complaint_id, other_jurisdiction_id = uuid4(), uuid4(), uuid4()
    asset_id, other_asset_id = uuid4(), uuid4()
    admin_id, department_id = uuid4(), uuid4()
    with engine.begin() as connection:
        assert connection.scalar(text("SELECT PostGIS_Version()"))
        assert {"refresh_token_sessions", "auth_rate_limit_buckets"}.issubset(set(inspect(connection).get_table_names()))
        refresh_indexes = {item["name"] for item in inspect(connection).get_indexes("refresh_token_sessions")}
        assert {"ix_refresh_sessions_family_state", "ix_refresh_token_sessions_user_id", "ix_refresh_token_sessions_expires_at"}.issubset(refresh_indexes)
        assert "ix_auth_rate_limit_buckets_expires_at" in {item["name"] for item in inspect(connection).get_indexes("auth_rate_limit_buckets")}
        geometry_columns = connection.execute(text("""
            SELECT f_table_name, type, coord_dimension, srid
            FROM geometry_columns
            WHERE f_table_schema = 'public'
              AND f_geometry_column = 'location_geom'
              AND f_table_name IN ('complaints', 'infrastructure_assets')
        """)).all()
        assert {(row.f_table_name, row.type, row.coord_dimension, row.srid) for row in geometry_columns} == {
            ("complaints", "POINT", 2, 4326),
            ("infrastructure_assets", "POINT", 2, 4326),
        }
        spatial_indexes = {
            row.indexname: row.indexdef
            for row in connection.execute(text("""
                SELECT indexname, indexdef FROM pg_indexes
                WHERE schemaname = 'public'
                  AND indexname IN ('ix_complaints_location_geom', 'ix_assets_location_geom')
            """))
        }
        assert set(spatial_indexes) == {"ix_complaints_location_geom", "ix_assets_location_geom"}
        assert all("using gist" in definition.lower() for definition in spatial_indexes.values())
        complaint_checks = {item["name"] for item in inspect(connection).get_check_constraints("complaints")}
        asset_checks = {item["name"] for item in inspect(connection).get_check_constraints("infrastructure_assets")}
        assert {"ck_complaints_coordinate_pair", "ck_complaints_latitude_range", "ck_complaints_longitude_range"}.issubset(complaint_checks)
        assert "ck_assets_coordinate_pair" in asset_checks
        connection.execute(text("""
            INSERT INTO jurisdictions (id, code, name, level, is_active)
            VALUES (:id, 'phase2b1-test', 'Phase 2B.1 Test Area', 'legacy', true)
        """), {"id": jurisdiction_id})
        connection.execute(text("""
            INSERT INTO users (id, full_name, email, password_hash, role, jurisdiction, is_active, is_verified, created_at)
            VALUES (:id, 'PostGIS Test User', 'postgis-test@example.invalid', 'test-hash', 'CITIZEN', 'Phase 2B.1 Test Area', true, true, now())
        """), {"id": reporter_id})
        connection.execute(text("""
            INSERT INTO user_jurisdictions (user_id, jurisdiction_id, is_primary, created_at)
            VALUES (:user_id, :jurisdiction_id, true, now())
        """), {"user_id": reporter_id, "jurisdiction_id": jurisdiction_id})
        connection.execute(text("""
            INSERT INTO jurisdictions (id, code, name, level, is_active)
            VALUES (:id, 'phase2b1-other', 'Other Test Area', 'legacy', true)
        """), {"id": other_jurisdiction_id})
        connection.execute(text("""
            INSERT INTO users (id, full_name, email, password_hash, role, jurisdiction, is_active, is_verified, created_at)
            VALUES (:id, 'Other Test User', 'other-postgis-test@example.invalid', 'test-hash', 'CITIZEN', 'Other Test Area', true, true, now())
        """), {"id": other_reporter_id})
        connection.execute(text("""
            INSERT INTO user_jurisdictions (user_id, jurisdiction_id, is_primary, created_at)
            VALUES (:user_id, :jurisdiction_id, true, now())
        """), {"user_id": other_reporter_id, "jurisdiction_id": other_jurisdiction_id})
        connection.execute(text("""
            INSERT INTO complaints (id, public_id, reporter_id, title, description, category, priority, status, address,
                                    latitude, longitude, location_geom, is_synthetic, jurisdiction, jurisdiction_id, created_at, updated_at)
            VALUES (:id, 'JR-PG-INTEGRATION', :reporter_id, 'PostGIS point test', 'Runtime spatial and migration check',
                    'leakage', 'MEDIUM', 'SUBMITTED', 'Test location', 28.6, 77.2,
                    ST_SetSRID(ST_MakePoint(77.2, 28.6), 4326), false, 'Phase 2B.1 Test Area', :jurisdiction_id, now(), now())
        """), {"id": complaint_id, "reporter_id": reporter_id, "jurisdiction_id": jurisdiction_id})
        connection.execute(text("""
            INSERT INTO complaints (id, public_id, reporter_id, title, description, category, priority, status, address,
                                    latitude, longitude, location_geom, is_synthetic, jurisdiction, jurisdiction_id, created_at, updated_at)
            VALUES (:id, 'JR-PG-OTHER', :reporter_id, 'Other jurisdiction point', 'Must not leak across scope',
                    'leakage', 'MEDIUM', 'SUBMITTED', 'Other test area', 28.61, 77.21,
                    ST_SetSRID(ST_MakePoint(77.21, 28.61), 4326), false, 'Other Test Area', :jurisdiction_id, now(), now())
        """), {"id": other_complaint_id, "reporter_id": other_reporter_id, "jurisdiction_id": other_jurisdiction_id})
        connection.execute(text("""
            INSERT INTO infrastructure_assets (id, asset_code, name, asset_type, address, latitude, longitude, location_geom,
                                               is_synthetic, jurisdiction, jurisdiction_id, status)
            VALUES (:id, 'PG-ASSET-001', 'Test distribution asset', 'pipeline', 'Test location', 28.6, 77.2,
                    ST_SetSRID(ST_MakePoint(77.2, 28.6), 4326), false, 'Phase 2B.1 Test Area', :jurisdiction_id, 'operational')
        """), {"id": asset_id, "jurisdiction_id": jurisdiction_id})
        connection.execute(text("""
            INSERT INTO infrastructure_assets (id, asset_code, name, asset_type, address, latitude, longitude, location_geom,
                                               is_synthetic, jurisdiction, jurisdiction_id, status)
            VALUES (:id, 'PG-ASSET-002', 'Other distribution asset', 'pipeline', 'Other location', 28.61, 77.21,
                    ST_SetSRID(ST_MakePoint(77.21, 28.61), 4326), false, 'Other Test Area', :jurisdiction_id, 'operational')
        """), {"id": other_asset_id, "jurisdiction_id": other_jurisdiction_id})
        connection.execute(text("""
            INSERT INTO departments (id, code, name, is_active) VALUES (:id, 'pg-test-dept', 'PostGIS Test Department', true)
        """), {"id": department_id})
        connection.execute(text("""
            INSERT INTO department_jurisdictions (department_id, jurisdiction_id) VALUES (:department_id, :jurisdiction_id)
        """), {"department_id": department_id, "jurisdiction_id": jurisdiction_id})
        connection.execute(text("""
            INSERT INTO users (id, full_name, email, password_hash, role, department_id, jurisdiction, is_active, is_verified, created_at)
            VALUES (:id, 'Scoped PostGIS Admin', 'scoped-postgis-admin@example.invalid', 'test-hash', 'DEPARTMENT_ADMIN', :department_id, 'Phase 2B.1 Test Area', true, true, now())
        """), {"id": admin_id, "department_id": department_id})
        connection.execute(text("""
            INSERT INTO user_jurisdictions (user_id, jurisdiction_id, is_primary, created_at)
            VALUES (:user_id, :jurisdiction_id, true, now())
        """), {"user_id": admin_id, "jurisdiction_id": jurisdiction_id})
        geometry = connection.execute(text("""
            SELECT
                ST_SRID(location_geom) AS srid,
                ST_X(location_geom) AS x,
                ST_Y(location_geom) AS y
            FROM complaints
            WHERE id=:id
        """), {"id": complaint_id}).one()
        assert geometry.srid == 4326 and geometry.x == pytest.approx(77.2) and geometry.y == pytest.approx(28.6)
        assert connection.scalar(text("""
            SELECT ST_DWithin(
                location_geom::geography,
                ST_SetSRID(ST_MakePoint(77.2, 28.6),4326)::geography,
                10
            ) FROM complaints WHERE id=:id
        """), {"id": complaint_id}) is True
        foreign_keys = {item["name"] for item in inspect(connection).get_foreign_keys("maintenance_records")}
        assert "fk_maintenance_asset_jurisdiction" in foreign_keys

    with engine.begin() as connection:
        connection.execute(text("SET LOCAL enable_seqscan=off"))
        plan = "\n".join(row[0] for row in connection.execute(text("EXPLAIN SELECT id FROM complaints WHERE ST_Intersects(location_geom, ST_MakeEnvelope(77.1, 28.5, 77.3, 28.7, 4326))")))
        assert "ix_complaints_location_geom" in plan
        savepoint = connection.begin_nested()
        with pytest.raises(IntegrityError):
            connection.execute(text("UPDATE complaints SET latitude=95 WHERE id=:id"), {"id": complaint_id})
        savepoint.rollback()

        savepoint = connection.begin_nested()
        with pytest.raises(IntegrityError):
            connection.execute(text("""
                INSERT INTO maintenance_records (id, asset_id, jurisdiction_id, performed_by_id, summary, performed_at, is_synthetic)
                VALUES (:id, :asset_id, :jurisdiction_id, :user_id, 'Cross jurisdiction integrity check', now(), false)
            """), {"id": uuid4(), "asset_id": asset_id, "jurisdiction_id": other_jurisdiction_id, "user_id": reporter_id})
        savepoint.rollback()

    # Exercise the actual role/jurisdiction-protected APIs through a session
    # bound to this disposable PostgreSQL database.
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            headers = {"Authorization": f"Bearer {create_access_token(str(admin_id))}"}
            summary = client.get("/api/v1/admin/analytics/summary", headers=headers)
            assert summary.status_code == 200, summary.text
            assert summary.json()["total_complaints"] == 1
            features = client.get("/api/v1/gis/features?west=77&south=28&east=78&north=29&layers=incidents&layers=assets", headers=headers)
            assert features.status_code == 200, features.text
            assert {feature["id"] for feature in features.json()["features"]} == {str(complaint_id), str(asset_id)}
    finally:
        app.dependency_overrides.pop(get_db, None)

    engine.dispose()
    command.downgrade(config, "0002_postgis_gis")
    engine = create_engine(POSTGRES_TEST_DATABASE_URL, pool_pre_ping=True)
    with engine.connect() as connection:
        old_record = connection.execute(text("SELECT id, jurisdiction FROM complaints WHERE id=:id"), {"id": complaint_id}).one()
        assert str(old_record.id) == str(complaint_id) and old_record.jurisdiction == "Phase 2B.1 Test Area"
        old_asset = connection.execute(text("SELECT id, asset_code, jurisdiction, latitude, longitude FROM infrastructure_assets WHERE id=:id"), {"id": asset_id}).one()
        assert str(old_asset.id) == str(asset_id) and old_asset.asset_code == "PG-ASSET-001"
        assert old_asset.jurisdiction == "Phase 2B.1 Test Area" and old_asset.latitude == pytest.approx(28.6) and old_asset.longitude == pytest.approx(77.2)
    engine.dispose()
    command.upgrade(config, "head")
    engine = create_engine(POSTGRES_TEST_DATABASE_URL, pool_pre_ping=True)
    with engine.connect() as connection:
        # Downgrading through 0003 intentionally removes normalized jurisdiction
        # rows and IDs. Re-upgrade may therefore assign a fresh UUID; preserve
        # semantic scope and relationships through the retained legacy labels.
        upgraded = connection.execute(text("""
            SELECT c.id, c.jurisdiction, c.jurisdiction_id,
                   j.name AS resolved_name, j.level AS resolved_level
            FROM complaints c
            JOIN jurisdictions j ON j.id = c.jurisdiction_id
            WHERE c.id = :id
        """), {"id": complaint_id}).one()
        assert str(upgraded.id) == str(complaint_id)
        assert upgraded.jurisdiction == "Phase 2B.1 Test Area"
        assert upgraded.resolved_name == "Phase 2B.1 Test Area" and upgraded.resolved_level == "legacy"
        assert connection.scalar(text("SELECT count(*) FROM user_jurisdictions WHERE user_id=:id"), {"id": reporter_id}) == 1
        membership = connection.execute(text("""
            SELECT jurisdiction_id, is_primary FROM user_jurisdictions WHERE user_id = :id
        """), {"id": reporter_id}).one()
        assert str(membership.jurisdiction_id) == str(upgraded.jurisdiction_id) and membership.is_primary is True
        upgraded_asset = connection.execute(text("""
            SELECT a.id, a.jurisdiction, a.jurisdiction_id,
                   j.name AS resolved_name, j.level AS resolved_level
            FROM infrastructure_assets a
            JOIN jurisdictions j ON j.id = a.jurisdiction_id
            WHERE a.id = :id
        """), {"id": asset_id}).one()
        assert str(upgraded_asset.id) == str(asset_id)
        assert upgraded_asset.jurisdiction == "Phase 2B.1 Test Area"
        assert upgraded_asset.resolved_name == "Phase 2B.1 Test Area" and upgraded_asset.resolved_level == "legacy"
        assert str(upgraded_asset.jurisdiction_id) == str(upgraded.jurisdiction_id)
    engine.dispose()
