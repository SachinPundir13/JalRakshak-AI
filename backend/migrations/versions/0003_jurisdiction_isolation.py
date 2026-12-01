"""Add normalized jurisdiction ownership and user memberships.

Revision ID: 0003_jurisdiction_isolation
Revises: 0002_postgis_gis
"""
import hashlib
import re
import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect, select

revision = "0003_jurisdiction_isolation"
down_revision = "0002_postgis_gis"
branch_labels = None
depends_on = None


def _tables() -> set[str]:
    return set(inspect(op.get_bind()).get_table_names())


def _columns(table: str) -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns(table)}


def _create_tables() -> None:
    tables = _tables()
    if "jurisdictions" not in tables:
        op.create_table(
            "jurisdictions",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("code", sa.String(100), nullable=False, unique=True),
            sa.Column("name", sa.String(160), nullable=False),
            sa.Column("level", sa.String(24), nullable=False, server_default="legacy"),
            sa.Column("parent_id", sa.Uuid(), sa.ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.UniqueConstraint("parent_id", "name", name="uq_jurisdiction_sibling_name"),
            sa.CheckConstraint("level IN ('state','district','municipality','ward','legacy')", name="ck_jurisdiction_level"),
        )
    if "departments" not in tables:
        op.create_table(
            "departments",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("code", sa.String(80), nullable=False, unique=True),
            sa.Column("name", sa.String(180), nullable=False, unique=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        )
    tables = _tables()
    if "department_jurisdictions" not in tables:
        op.create_table(
            "department_jurisdictions",
            sa.Column("department_id", sa.Uuid(), sa.ForeignKey("departments.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("jurisdiction_id", sa.Uuid(), sa.ForeignKey("jurisdictions.id", ondelete="CASCADE"), primary_key=True),
        )
    if "user_jurisdictions" not in tables:
        op.create_table(
            "user_jurisdictions",
            sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("jurisdiction_id", sa.Uuid(), sa.ForeignKey("jurisdictions.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("assigned_by_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    for table, name in (
        ("jurisdictions", "ix_jurisdictions_code"),
        ("jurisdictions", "ix_jurisdictions_name"),
        ("jurisdictions", "ix_jurisdictions_parent_id"),
        ("departments", "ix_departments_code"),
    ):
        if name not in {item["name"] for item in inspect(op.get_bind()).get_indexes(table)}:
            column = name.removeprefix("ix_" + table + "_")
            op.create_index(name, table, [column])
    if "ix_user_jurisdictions_jurisdiction_user" not in {item["name"] for item in inspect(op.get_bind()).get_indexes("user_jurisdictions")}:
        op.create_index("ix_user_jurisdictions_jurisdiction_user", "user_jurisdictions", ["jurisdiction_id", "user_id"])


def _add_fk_column(table: str, name: str, target: str) -> None:
    if name in _columns(table):
        return
    column = sa.Column(name, sa.Uuid(), nullable=True)
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table(table) as batch:
            batch.add_column(column)
            batch.create_foreign_key(f"fk_{table}_{name}", target, [name], ["id"], ondelete="RESTRICT" if name != "department_id" else "SET NULL")
    else:
        column.append_foreign_key(sa.ForeignKey(f"{target}.id", ondelete="RESTRICT" if name != "department_id" else "SET NULL"))
        op.add_column(table, column)


def _normalize(value: str) -> str:
    return " ".join(value.split()).casefold()


def _legacy_code(value: str, normalized: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")[:64] or "area"
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]
    return f"legacy-{slug}-{digest}"


def upgrade() -> None:
    _create_tables()
    _add_fk_column("users", "department_id", "departments")
    owners = {
        "users": "jurisdiction",
        "complaints": "jurisdiction",
        "infrastructure_assets": "jurisdiction",
        "water_quality_records": "jurisdiction",
    }
    for table in owners:
        _add_fk_column(table, "jurisdiction_id", "jurisdictions")
    _add_fk_column("assignments", "jurisdiction_id", "jurisdictions")
    _add_fk_column("maintenance_records", "jurisdiction_id", "jurisdictions")

    bind = op.get_bind()
    metadata = sa.MetaData()
    jurisdictions = sa.Table("jurisdictions", metadata, autoload_with=bind)
    jurisdiction_map: dict[str, tuple[str | None, str]] = {}
    for table_name, legacy_column in owners.items():
        table = sa.Table(table_name, metadata, autoload_with=bind)
        for row in bind.execute(select(table.c[legacy_column]).where(table.c[legacy_column].is_not(None))).all():
            name = " ".join(row[0].split())
            if name and _normalize(name) not in jurisdiction_map:
                normalized = _normalize(name)
                # A legacy free-text label cannot safely identify a node in the
                # normalized hierarchy. Reuse only one unambiguous legacy node;
                # otherwise create a separate legacy node (never choose a state,
                # district, or municipality by coincidental name).
                existing_rows = bind.execute(select(jurisdictions.c.id, jurisdictions.c.name).where(jurisdictions.c.level == "legacy")).all()
                existing = [item for item in existing_rows if _normalize(item.name) == normalized]
                if len(existing) == 1:
                    jurisdiction_map[normalized] = (existing[0].id, existing[0].name)
                elif len(existing) > 1:
                    # Ambiguous historical mapping: leave related FK values NULL.
                    jurisdiction_map[normalized] = (None, "")
                else:
                    # Reflected UUID columns are string-backed on SQLite and
                    # native UUID on PostgreSQL; UUID strings work on both.
                    jurisdiction_id = str(uuid.uuid4())
                    bind.execute(jurisdictions.insert().values(id=jurisdiction_id, code=_legacy_code(name, normalized), name=name, level="legacy", is_active=True))
                    jurisdiction_map[normalized] = (jurisdiction_id, name)

    for table_name, legacy_column in owners.items():
        table = sa.Table(table_name, metadata, autoload_with=bind)
        rows = bind.execute(select(table.c.id, table.c[legacy_column]).where(table.c[legacy_column].is_not(None), table.c.jurisdiction_id.is_(None))).all()
        for row in rows:
            mapped = jurisdiction_map.get(_normalize(row[1]))
            if mapped and mapped[0] is not None:
                bind.execute(table.update().where(table.c.id == row.id).values(jurisdiction_id=mapped[0]))

    users = sa.Table("users", metadata, autoload_with=bind)
    memberships = sa.Table("user_jurisdictions", metadata, autoload_with=bind)
    for row in bind.execute(select(users.c.id, users.c.jurisdiction)).all():
        mapped = jurisdiction_map.get(_normalize(row.jurisdiction)) if row.jurisdiction else None
        if mapped and mapped[0] is not None:
            exists = bind.execute(select(memberships.c.user_id).where(memberships.c.user_id == row.id, memberships.c.jurisdiction_id == mapped[0])).first()
            if not exists:
                bind.execute(memberships.insert().values(user_id=row.id, jurisdiction_id=mapped[0], assigned_by_id=None, is_primary=True, created_at=sa.func.current_timestamp()))

    assignments = sa.Table("assignments", metadata, autoload_with=bind)
    complaints = sa.Table("complaints", metadata, autoload_with=bind)
    bind.execute(assignments.update().where(assignments.c.jurisdiction_id.is_(None)).values(jurisdiction_id=select(complaints.c.jurisdiction_id).where(complaints.c.id == assignments.c.complaint_id).scalar_subquery()))
    maintenance = sa.Table("maintenance_records", metadata, autoload_with=bind)
    assets = sa.Table("infrastructure_assets", metadata, autoload_with=bind)
    bind.execute(maintenance.update().where(maintenance.c.jurisdiction_id.is_(None)).values(jurisdiction_id=select(assets.c.jurisdiction_id).where(assets.c.id == maintenance.c.asset_id).scalar_subquery()))

    for table_name in (*owners.keys(), "assignments", "maintenance_records"):
        index_name = f"ix_{table_name}_jurisdiction_id"
        if index_name not in {item["name"] for item in inspect(bind).get_indexes(table_name)}:
            op.create_index(index_name, table_name, ["jurisdiction_id"])
    if "ix_users_department_id" not in {item["name"] for item in inspect(bind).get_indexes("users")}:
        op.create_index("ix_users_department_id", "users", ["department_id"])


def downgrade() -> None:
    bind = op.get_bind()
    # The fresh-install baseline uses current metadata and can therefore contain
    # integrity constraints introduced later. Remove those before dropping the
    # ownership columns; pre-existing installations at 0003 simply skip this.
    later_constraints = {
        "water_quality_records": [("fk_quality_asset_jurisdiction", "foreignkey")],
        "maintenance_records": [("fk_maintenance_asset_jurisdiction", "foreignkey")],
        "assignments": [("fk_assignments_worker_user", "foreignkey"), ("fk_assignments_complaint_jurisdiction", "foreignkey")],
        "field_workers": [("uq_field_workers_id_user", "unique")],
        "infrastructure_assets": [("uq_assets_id_jurisdiction", "unique")],
        "complaints": [("uq_complaints_id_jurisdiction", "unique")],
    }
    for table, constraints in later_constraints.items():
        present = {item.get("name") for item in inspect(bind).get_foreign_keys(table)} | {item.get("name") for item in inspect(bind).get_unique_constraints(table)}
        for name, kind in constraints:
            if name not in present:
                continue
            if bind.dialect.name == "sqlite":
                with op.batch_alter_table(table) as batch:
                    batch.drop_constraint(name, type_=kind)
            else:
                op.drop_constraint(name, table, type_=kind)
    for table, columns in (
        ("maintenance_records", ("jurisdiction_id",)),
        ("assignments", ("jurisdiction_id",)),
        ("water_quality_records", ("jurisdiction_id",)),
        ("infrastructure_assets", ("jurisdiction_id",)),
        ("complaints", ("jurisdiction_id",)),
        ("users", ("jurisdiction_id", "department_id")),
    ):
        for column in columns:
            index = f"ix_{table}_{column}"
            if index in {item["name"] for item in inspect(bind).get_indexes(table)}:
                op.drop_index(index, table_name=table)
        present_columns = [column for column in columns if column in _columns(table)]
        if present_columns:
            if bind.dialect.name == "sqlite":
                with op.batch_alter_table(table) as batch:
                    for column in present_columns:
                        batch.drop_column(column)
            else:
                for column in present_columns:
                    op.drop_column(table, column)
    op.drop_index("ix_user_jurisdictions_jurisdiction_user", table_name="user_jurisdictions")
    op.drop_table("user_jurisdictions")
    op.drop_table("department_jurisdictions")
    op.drop_index("ix_departments_code", table_name="departments")
    op.drop_table("departments")
    op.drop_index("ix_jurisdictions_parent_id", table_name="jurisdictions")
    op.drop_index("ix_jurisdictions_name", table_name="jurisdictions")
    op.drop_index("ix_jurisdictions_code", table_name="jurisdictions")
    op.drop_table("jurisdictions")
