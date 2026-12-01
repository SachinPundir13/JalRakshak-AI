import importlib.util
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.core.config import settings


def _load_0008_migration():
    migration_path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0008_dataset_imports.py"
    spec = importlib.util.spec_from_file_location("test_migration_0008_dataset_imports", migration_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_0008_downgrade_with_catalog(monkeypatch, unique_constraints, indexes):
    migration = _load_0008_migration()
    dropped = []

    class Inspector:
        def get_table_names(self):
            return ["dataset_collections"]

        def get_unique_constraints(self, table):
            assert table == "dataset_collections"
            return unique_constraints

        def get_indexes(self, table):
            assert table == "dataset_collections"
            return indexes

    class Operations:
        def get_bind(self):
            return object()

        def drop_index(self, name, table_name):
            dropped.append((name, table_name))

    monkeypatch.setattr(migration, "inspect", lambda bind: Inspector())
    monkeypatch.setattr(migration, "op", Operations())
    migration.downgrade()
    return dropped


def test_0007_dataset_collection_migration_adds_indexes_and_documents_destructive_downgrade(tmp_path, monkeypatch):
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'collections.sqlite').as_posix()}"
    monkeypatch.setattr(settings, "database_url", database_url)
    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "migrations"))
    command.upgrade(config, "0006_ai_inspections")
    engine = create_engine(database_url)
    # Model-dependent 0001 may create future tables on fresh databases. Simulate
    # an already-deployed 0006 database that predates the dataset collection table.
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE dataset_collections")
    command.upgrade(config, "head")
    inspector = inspect(engine)
    assert "dataset_collections" in inspector.get_table_names()
    assert {item["name"] for item in inspector.get_indexes("dataset_collections")} >= {
        "ix_dataset_collections_department_id",
        "ix_dataset_collections_jurisdiction_id",
        "ix_dataset_collections_created_by_id",
        "ix_dataset_collections_scope_created",
    }
    assert {item["name"] for item in inspector.get_unique_constraints("dataset_collections")} == {
        "uq_dataset_collection_scope_name",
    }
    assert {item["name"] for item in inspector.get_check_constraints("dataset_collections")} == {
        "ck_dataset_collections_status",
    }
    assert "fk_dataset_collections_department_jurisdiction" in {
        item["name"] for item in inspector.get_foreign_keys("dataset_collections")
    }
    command.downgrade(config, "0006_ai_inspections")
    assert "dataset_collections" not in inspect(engine).get_table_names()
    command.upgrade(config, "head")
    assert "dataset_collections" in inspect(engine).get_table_names()
    engine.dispose()


def test_0008_dataset_import_migration_adds_scoped_tables_and_reversible_boundary(tmp_path, monkeypatch):
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'dataset-imports.sqlite').as_posix()}"
    monkeypatch.setattr(settings, "database_url", database_url)
    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "migrations"))
    command.upgrade(config, "0007_dataset_collections")
    engine = create_engine(database_url)
    # 0001 uses current metadata; remove Phase 3D increment-2 tables to model
    # a database that was genuinely deployed at revision 0007.
    with engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        for table in (
            "dataset_export_logs", "dataset_releases", "dataset_annotation_reviews",
            "dataset_annotations", "dataset_annotation_tasks", "dataset_rights_reviews",
        ):
            connection.exec_driver_sql(f"DROP TABLE IF EXISTS {table}")
        connection.exec_driver_sql("DROP TABLE IF EXISTS dataset_images")
        connection.exec_driver_sql("DROP TABLE IF EXISTS dataset_imports")
    command.upgrade(config, "head")
    inspector = inspect(engine)
    assert {"dataset_imports", "dataset_images"}.issubset(inspector.get_table_names())
    assert {item["name"] for item in inspector.get_indexes("dataset_imports")} >= {
        "ix_dataset_imports_collection_created", "ix_dataset_imports_collection_id",
    }
    assert {item["name"] for item in inspector.get_indexes("dataset_images")} >= {
        "ix_dataset_images_scope_import", "ix_dataset_images_collection_id",
    }
    image_fks = {item["name"] for item in inspector.get_foreign_keys("dataset_images")}
    assert "fk_dataset_images_import_scope" in image_fks
    assert "fk_dataset_images_duplicate_same_collection" in image_fks
    assert "uq_dataset_images_collection_sha256" in {
        item["name"] for item in inspector.get_unique_constraints("dataset_images")
    }
    assert "uq_dataset_images_id_full_scope" in {
        item["name"] for item in inspector.get_indexes("dataset_images")
    }
    command.downgrade(config, "0008_dataset_imports")
    assert "uq_dataset_images_id_full_scope" not in {
        item["name"] for item in inspect(engine).get_indexes("dataset_images")
    }
    command.upgrade(config, "head")
    assert "uq_dataset_images_id_full_scope" in {
        item["name"] for item in inspect(engine).get_indexes("dataset_images")
    }
    command.downgrade(config, "0007_dataset_collections")
    assert not {"dataset_imports", "dataset_images"}.intersection(inspect(engine).get_table_names())
    # The fresh-install 0001 metadata baseline owns this key through a unique
    # constraint; downgrading 0008 must preserve it for revision 0007.
    assert "uq_dataset_collections_id_scope" in {
        item["name"] for item in inspect(engine).get_unique_constraints("dataset_collections")
    }
    command.upgrade(config, "head")
    assert {"dataset_imports", "dataset_images"}.issubset(inspect(engine).get_table_names())
    assert "uq_dataset_collections_id_scope" in {
        item["name"] for item in inspect(engine).get_unique_constraints("dataset_collections")
    }
    engine.dispose()


def test_0009_downgrade_preserves_preexisting_scope_unique_constraint(tmp_path, monkeypatch):
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'dataset-governance-baseline.sqlite').as_posix()}"
    monkeypatch.setattr(settings, "database_url", database_url)
    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "migrations"))
    command.upgrade(config, "head")
    engine = create_engine(database_url)

    image_constraints = {
        item["name"] for item in inspect(engine).get_unique_constraints("dataset_images")
    }
    assert "uq_dataset_images_id_full_scope" in image_constraints

    command.downgrade(config, "0008_dataset_imports")
    image_constraints = {
        item["name"] for item in inspect(engine).get_unique_constraints("dataset_images")
    }
    assert "uq_dataset_images_id_full_scope" in image_constraints
    assert "uq_dataset_images_id_full_scope" not in {
        item["name"] for item in inspect(engine).get_indexes("dataset_images")
    }

    command.upgrade(config, "head")
    assert "uq_dataset_images_id_full_scope" in {
        item["name"] for item in inspect(engine).get_unique_constraints("dataset_images")
    }
    engine.dispose()


def test_0008_downgrade_preserves_postgresql_constraint_owned_index(monkeypatch):
    dropped = _run_0008_downgrade_with_catalog(
        monkeypatch,
        unique_constraints=[{"name": "uq_dataset_collections_id_scope"}],
        indexes=[{
            "name": "uq_dataset_collections_id_scope",
            "unique": True,
            "duplicates_constraint": "uq_dataset_collections_id_scope",
        }],
    )

    assert dropped == []


def test_0008_downgrade_preserves_index_marked_as_constraint_duplicate(monkeypatch):
    dropped = _run_0008_downgrade_with_catalog(
        monkeypatch,
        unique_constraints=[],
        indexes=[{
            "name": "uq_dataset_collections_id_scope",
            "unique": True,
            "duplicates_constraint": "uq_dataset_collections_id_scope",
        }],
    )

    assert dropped == []


def test_0008_downgrade_drops_standalone_scope_unique_index(monkeypatch):
    dropped = _run_0008_downgrade_with_catalog(
        monkeypatch,
        unique_constraints=[],
        indexes=[{
            "name": "uq_dataset_collections_id_scope",
            "unique": True,
        }],
    )

    assert dropped == [(
        "uq_dataset_collections_id_scope",
        "dataset_collections",
    )]
