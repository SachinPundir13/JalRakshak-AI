import importlib.util
from io import StringIO
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


def _load_0004_migration():
    migration_path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0004_spatial_integrity.py"
    spec = importlib.util.spec_from_file_location("test_migration_0004_spatial_integrity", migration_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_postgresql_assignment_and_operational_foreign_keys_compile_with_correct_arguments(monkeypatch):
    migration = _load_0004_migration()

    class EmptyConstraintInspector:
        def get_check_constraints(self, table):
            return []

        def get_unique_constraints(self, table):
            return []

        def get_foreign_keys(self, table):
            return []

    output = StringIO()
    operations = Operations(MigrationContext.configure(
        dialect_name="postgresql",
        opts={"as_sql": True, "output_buffer": output},
    ))
    monkeypatch.setattr(migration, "inspect", lambda bind: EmptyConstraintInspector())
    monkeypatch.setattr(migration, "op", operations)

    migration._add_constraints("assignments", [
        sa.ForeignKeyConstraint(
            ["complaint_id", "jurisdiction_id"],
            ["complaints.id", "complaints.jurisdiction_id"],
            name="fk_assignments_complaint_jurisdiction",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["field_worker_id", "field_worker_user_id"],
            ["field_workers.id", "field_workers.user_id"],
            name="fk_assignments_worker_user",
            ondelete="RESTRICT",
        ),
    ])
    migration._add_constraints("maintenance_records", [
        sa.ForeignKeyConstraint(
            ["asset_id", "jurisdiction_id"],
            ["infrastructure_assets.id", "infrastructure_assets.jurisdiction_id"],
            name="fk_maintenance_asset_jurisdiction",
            ondelete="RESTRICT",
        ),
    ])
    migration._add_constraints("water_quality_records", [
        sa.ForeignKeyConstraint(
            ["asset_id", "jurisdiction_id"],
            ["infrastructure_assets.id", "infrastructure_assets.jurisdiction_id"],
            name="fk_quality_asset_jurisdiction",
            ondelete="RESTRICT",
        ),
    ])

    ddl = output.getvalue()
    assert "CONSTRAINT fk_assignments_complaint_jurisdiction FOREIGN KEY(complaint_id, jurisdiction_id) REFERENCES complaints (id, jurisdiction_id) ON DELETE CASCADE" in ddl
    assert "CONSTRAINT fk_assignments_worker_user FOREIGN KEY(field_worker_id, field_worker_user_id) REFERENCES field_workers (id, user_id) ON DELETE RESTRICT" in ddl
    assert "FOREIGN KEY(asset_id, jurisdiction_id) REFERENCES infrastructure_assets (id, jurisdiction_id) ON DELETE RESTRICT" in ddl
    assert "fk_maintenance_asset_jurisdiction" in ddl
    assert "fk_quality_asset_jurisdiction" in ddl
