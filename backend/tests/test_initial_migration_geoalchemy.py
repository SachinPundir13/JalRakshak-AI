"""Regression coverage for GeoAlchemy2's table DDL event ordering."""
import subprocess
import sys
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _run_isolated_upgrade_probe(dialect: str) -> None:
    # A subprocess gives each test a fresh module cache. Otherwise another test
    # could have imported GeoAlchemy2 already and conceal the late-import bug.
    script = r'''
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

from alembic import op
from sqlalchemy import Column, MetaData, String, Table

from app.db import Base
from app import models  # noqa: F401

assert "geoalchemy2" not in sys.modules, "probe must begin before GeoAlchemy2 is imported"
bind = SimpleNamespace(dialect=SimpleNamespace(name=__DIALECT__))
op.get_bind = lambda: bind
op.execute = lambda statement: None
create_all_calls = []

def observe_create_all(*, bind):
    create_all_calls.append(bind)
    if __DIALECT__ == "postgresql":
        assert "geoalchemy2" in sys.modules, "GeoAlchemy2 must be imported before create_all starts"
        probe = Table("geoalchemy_listener_probe", MetaData(), Column("value", String(20)))
        probe.dispatch.before_create(probe, bind, checkfirst=False)
        assert "_saved_columns" in probe.info, "GeoAlchemy2 before_create listener was not registered"
    else:
        assert "geoalchemy2" not in sys.modules, "SQLite migration must not import GeoAlchemy2"

Base.metadata.create_all = observe_create_all
migration_path = Path("migrations/versions/0001_initial.py").resolve()
spec = importlib.util.spec_from_file_location("migration_0001_probe", migration_path)
migration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)
migration.upgrade()
assert len(create_all_calls) == 1
'''.replace("__DIALECT__", repr(dialect))

    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_postgresql_migration_registers_geoalchemy_listeners_before_create_all():
    _run_isolated_upgrade_probe("postgresql")


def test_sqlite_migration_does_not_import_geoalchemy():
    _run_isolated_upgrade_probe("sqlite")
