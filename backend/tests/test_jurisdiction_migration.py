from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError

from app.core.config import settings


def test_legacy_records_are_preserved_and_only_exact_labels_are_backfilled(tmp_path, monkeypatch):
    database_path = tmp_path / "legacy.sqlite"
    database_url = f"sqlite+pysqlite:///{database_path.as_posix()}"
    monkeypatch.setattr(settings, "database_url", database_url)
    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "migrations"))
    command.upgrade(config, "head")
    command.downgrade(config, "0003_jurisdiction_isolation")
    command.downgrade(config, "0002_postgis_gis")
    with pytest.raises(RuntimeError, match="Downgrade through 0002_postgis_gis is intentionally unsupported"):
        command.downgrade(config, "0001_initial")

    engine = create_engine(database_url)
    event.listen(engine, "connect", lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"))
    inspector = inspect(engine)
    assert "jurisdiction_id" not in {column["name"] for column in inspector.get_columns("complaints")}
    user_id, complaint_id = uuid.uuid4(), uuid.uuid4()
    asset_id, missing_label_complaint_id = uuid.uuid4(), uuid.uuid4()
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO users (id, full_name, email, password_hash, role, jurisdiction, is_active, is_verified, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(user_id), "Legacy Citizen", "legacy@example.in", "already-hashed", "CITIZEN", "Oldtown", 1, 1, "2026-01-01 00:00:00"),
        )
        connection.exec_driver_sql(
            "INSERT INTO complaints (id, public_id, reporter_id, title, description, category, priority, status, address, jurisdiction, is_synthetic, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(complaint_id), "JR-LEGACY-1", str(user_id), "Legacy leak", "Existing complaint record", "leakage", "MEDIUM", "SUBMITTED", "Oldtown road", " Oldtown ", 0, "2026-01-01 00:00:00", "2026-01-01 00:00:00"),
        )
        connection.exec_driver_sql(
            "INSERT INTO infrastructure_assets (id, asset_code, name, asset_type, address, jurisdiction, status, is_synthetic) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (str(asset_id), "LEGACY-ASSET-1", "Legacy pipeline", "pipeline", "Oldtown road", "  OLDTOWN  ", "operational", 0),
        )
        connection.exec_driver_sql(
            "INSERT INTO complaints (id, public_id, reporter_id, title, description, category, priority, status, address, jurisdiction, is_synthetic, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(missing_label_complaint_id), "JR-LEGACY-NO-SCOPE", str(user_id), "Unscoped legacy report", "No source jurisdiction label", "leakage", "MEDIUM", "SUBMITTED", "Unknown road", None, 0, "2026-01-01 00:00:00", "2026-01-01 00:00:00"),
        )
    engine.dispose()

    command.upgrade(config, "0004_spatial_integrity")
    engine = create_engine(database_url)
    assignment_columns = {item["name"]: item for item in inspect(engine).get_columns("assignments")}
    assert assignment_columns["field_worker_user_id"]["nullable"] is False
    assignment_fks = {
        item["name"]: item for item in inspect(engine).get_foreign_keys("assignments")
    }
    complaint_fk = assignment_fks["fk_assignments_complaint_jurisdiction"]
    assert complaint_fk["constrained_columns"] == ["complaint_id", "jurisdiction_id"]
    assert complaint_fk["referred_table"] == "complaints"
    assert complaint_fk["referred_columns"] == ["id", "jurisdiction_id"]
    assert complaint_fk["options"].get("ondelete") == "CASCADE"
    worker_fk = assignment_fks["fk_assignments_worker_user"]
    assert worker_fk["constrained_columns"] == ["field_worker_id", "field_worker_user_id"]
    assert worker_fk["referred_table"] == "field_workers"
    assert worker_fk["referred_columns"] == ["id", "user_id"]
    assert worker_fk["options"].get("ondelete") == "RESTRICT"
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    event.listen(engine, "connect", lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"))
    with engine.connect() as connection:
        user = connection.exec_driver_sql("SELECT id, jurisdiction_id FROM users WHERE id = ?", (str(user_id),)).one()
        complaint = connection.exec_driver_sql("SELECT id, public_id, jurisdiction_id FROM complaints WHERE id = ?", (str(complaint_id),)).one()
        asset = connection.exec_driver_sql("SELECT id, asset_code, jurisdiction, jurisdiction_id FROM infrastructure_assets WHERE id = ?", (str(asset_id),)).one()
        missing_label_complaint = connection.exec_driver_sql("SELECT id, jurisdiction_id FROM complaints WHERE id = ?", (str(missing_label_complaint_id),)).one()
        membership = connection.exec_driver_sql("SELECT user_id, jurisdiction_id, is_primary FROM user_jurisdictions WHERE user_id = ?", (str(user_id),)).one()
        jurisdiction = connection.exec_driver_sql("SELECT name, level FROM jurisdictions WHERE id = ?", (complaint.jurisdiction_id,)).one()
    assert user.id == str(user_id)
    assert complaint.id == str(complaint_id) and complaint.public_id == "JR-LEGACY-1"
    assert user.jurisdiction_id == complaint.jurisdiction_id == membership.jurisdiction_id
    assert membership.is_primary in (True, 1)
    assert jurisdiction.name == "Oldtown" and jurisdiction.level == "legacy"
    assert asset.id == str(asset_id) and asset.asset_code == "LEGACY-ASSET-1"
    assert asset.jurisdiction == "  OLDTOWN  " and asset.jurisdiction_id == complaint.jurisdiction_id
    assert missing_label_complaint.id == str(missing_label_complaint_id)
    assert missing_label_complaint.jurisdiction_id is None
    assert "ix_complaints_location_geom" in {item["name"] for item in inspect(engine).get_indexes("complaints")}
    assert "ck_complaints_latitude_range" in {item["name"] for item in inspect(engine).get_check_constraints("complaints")}
    assert "fk_assignments_complaint_jurisdiction" in {item["name"] for item in inspect(engine).get_foreign_keys("assignments")}
    assert "fk_assignments_worker_user" in {item["name"] for item in inspect(engine).get_foreign_keys("assignments")}
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        connection.commit()
        tx = connection.begin()
        try:
            connection.exec_driver_sql("UPDATE complaints SET latitude = 95 WHERE id = ?", (str(complaint_id),))
        except IntegrityError:
            tx.rollback()
        else:
            tx.rollback()
            raise AssertionError("Latitude range constraint did not reject an invalid coordinate")
        other_jurisdiction_id, worker_id = uuid.uuid4(), uuid.uuid4()
        tx = connection.begin()
        connection.exec_driver_sql(
            "INSERT INTO jurisdictions (id, code, name, level, is_active) VALUES (?, ?, ?, ?, ?)",
            (str(other_jurisdiction_id), "other-test-area", "Other test area", "legacy", 1),
        )
        connection.exec_driver_sql(
            "INSERT INTO field_workers (id, user_id, employee_code, zone, availability) VALUES (?, ?, ?, ?, ?)",
            (str(worker_id), str(user_id), "MIGRATION-TEST-WORKER", "Test", "available"),
        )
        try:
            connection.exec_driver_sql(
                "INSERT INTO assignments (id, complaint_id, jurisdiction_id, field_worker_id, field_worker_user_id, assigned_by_id, assigned_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), str(complaint_id), str(other_jurisdiction_id), str(worker_id), str(user_id), str(user_id), "2026-01-01 00:00:00"),
            )
        except IntegrityError:
            tx.rollback()
        else:
            tx.rollback()
            raise AssertionError("Assignment cross-jurisdiction constraint did not reject mismatched ownership")
    engine.dispose()
    command.downgrade(config, "0003_jurisdiction_isolation")
    engine = create_engine(database_url)
    assert "uq_complaints_id_jurisdiction" not in {item.get("name") for item in inspect(engine).get_unique_constraints("complaints")}
    engine.dispose()


def test_destructive_jurisdiction_downgrade_reconstructs_semantic_scope(tmp_path, monkeypatch):
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'jurisdiction-round-trip.sqlite').as_posix()}"
    monkeypatch.setattr(settings, "database_url", database_url)
    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "migrations"))
    command.upgrade(config, "head")

    original_scope_id, user_id, complaint_id, asset_id = (uuid.uuid4() for _ in range(4))
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO jurisdictions (id, code, name, level, is_active) VALUES (?, ?, ?, ?, ?)",
            (str(original_scope_id), "roundtrip-ward", "Roundtrip Ward", "ward", 1),
        )
        connection.exec_driver_sql(
            "INSERT INTO users (id, full_name, email, password_hash, role, jurisdiction, jurisdiction_id, is_active, is_verified, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(user_id), "Round Trip Citizen", "roundtrip@example.in", "already-hashed", "CITIZEN", "Roundtrip Ward", str(original_scope_id), 1, 1, "2026-01-01 00:00:00"),
        )
        connection.exec_driver_sql(
            "INSERT INTO user_jurisdictions (user_id, jurisdiction_id, is_primary, created_at) VALUES (?, ?, ?, ?)",
            (str(user_id), str(original_scope_id), 1, "2026-01-01 00:00:00"),
        )
        connection.exec_driver_sql(
            "INSERT INTO complaints (id, public_id, reporter_id, title, description, category, priority, status, address, jurisdiction, jurisdiction_id, is_synthetic, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(complaint_id), "JR-ROUNDTRIP-1", str(user_id), "Round trip leak", "Preserve the legacy scope relationship", "leakage", "MEDIUM", "SUBMITTED", "Ward road", "Roundtrip Ward", str(original_scope_id), 0, "2026-01-01 00:00:00", "2026-01-01 00:00:00"),
        )
        connection.exec_driver_sql(
            "INSERT INTO infrastructure_assets (id, asset_code, name, asset_type, address, jurisdiction, jurisdiction_id, status, is_synthetic) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(asset_id), "ROUNDTRIP-ASSET", "Round trip pipeline", "pipeline", "Ward road", "Roundtrip Ward", str(original_scope_id), "operational", 0),
        )
    engine.dispose()

    # Revision 0003 explicitly drops normalized scope IDs and memberships.
    # The free-text labels and operational record keys remain for re-backfill.
    command.downgrade(config, "0002_postgis_gis")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        legacy = connection.exec_driver_sql(
            "SELECT c.id, c.jurisdiction, a.id, a.jurisdiction, u.jurisdiction "
            "FROM complaints c JOIN infrastructure_assets a ON a.id = ? JOIN users u ON u.id = c.reporter_id WHERE c.id = ?",
            (str(asset_id), str(complaint_id)),
        ).one()
    assert legacy[0] == str(complaint_id) and legacy[2] == str(asset_id)
    assert legacy[1] == legacy[3] == legacy[4] == "Roundtrip Ward"
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        restored = connection.exec_driver_sql(
            "SELECT c.id, c.jurisdiction_id, j.name, j.level, a.id, a.jurisdiction_id, "
            "u.jurisdiction_id, uj.jurisdiction_id, uj.is_primary "
            "FROM complaints c "
            "JOIN jurisdictions j ON j.id = c.jurisdiction_id "
            "JOIN infrastructure_assets a ON a.id = ? "
            "JOIN users u ON u.id = c.reporter_id "
            "JOIN user_jurisdictions uj ON uj.user_id = u.id AND uj.is_primary = 1 "
            "WHERE c.id = ?",
            (str(asset_id), str(complaint_id)),
        ).one()
    assert restored[0] == str(complaint_id) and restored[4] == str(asset_id)
    assert restored.name == "Roundtrip Ward" and restored.level == "legacy"
    assert restored.jurisdiction_id == restored[5] == restored[6] == restored[7]
    assert restored.is_primary in (True, 1)
    engine.dispose()


def test_ai_inspection_migration_upgrades_existing_0005_database(tmp_path, monkeypatch):
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'phase2e.sqlite').as_posix()}"
    monkeypatch.setattr(settings, "database_url", database_url)
    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "migrations"))
    command.upgrade(config, "0005_auth_security")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.exec_driver_sql("DROP TABLE IF EXISTS ai_inspection_reviews")
        connection.exec_driver_sql("DROP TABLE IF EXISTS ai_inspections")
        connection.exec_driver_sql("ALTER TABLE complaint_images RENAME TO complaint_images_legacy")
        connection.exec_driver_sql("""
            CREATE TABLE complaint_images (
                id CHAR(32) NOT NULL PRIMARY KEY,
                complaint_id CHAR(32) NOT NULL,
                uploaded_by_id CHAR(32) NOT NULL,
                storage_key VARCHAR(500) NOT NULL,
                original_filename VARCHAR(255) NOT NULL,
                content_type VARCHAR(100) NOT NULL,
                size_bytes INTEGER NOT NULL,
                created_at DATETIME NOT NULL,
                FOREIGN KEY(complaint_id) REFERENCES complaints(id) ON DELETE CASCADE,
                FOREIGN KEY(uploaded_by_id) REFERENCES users(id) ON DELETE RESTRICT
            )
        """)
        connection.exec_driver_sql("INSERT INTO complaint_images SELECT * FROM complaint_images_legacy")
        connection.exec_driver_sql("DROP TABLE complaint_images_legacy")
        connection.exec_driver_sql("CREATE INDEX ix_complaint_images_complaint_id ON complaint_images (complaint_id)")
        connection.commit()
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    inspector = inspect(engine)
    assert {"ai_inspections", "ai_inspection_reviews"}.issubset(set(inspector.get_table_names()))
    assert "fk_ai_inspections_complaint_jurisdiction" in {item["name"] for item in inspector.get_foreign_keys("ai_inspections")}
    assert "fk_ai_inspections_image_complaint" in {item["name"] for item in inspector.get_foreign_keys("ai_inspections")}
    assert "ck_ai_inspections_demo_has_no_prediction" in {item["name"] for item in inspector.get_check_constraints("ai_inspections")}
    assert "ix_ai_inspections_scope_review_created" in {item["name"] for item in inspector.get_indexes("ai_inspections")}
    assert "ix_complaint_images_id_complaint_unique" in {item["name"] for item in inspector.get_indexes("complaint_images")}
    engine.dispose()
    command.downgrade(config, "0005_auth_security")
    engine = create_engine(database_url)
    assert "ai_inspections" not in inspect(engine).get_table_names()
    assert "ai_inspection_reviews" not in inspect(engine).get_table_names()
    engine.dispose()
