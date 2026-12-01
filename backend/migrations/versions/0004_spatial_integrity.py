"""Constrain coordinates and same-jurisdiction operational references.

Revision ID: 0004_spatial_integrity
Revises: 0003_jurisdiction_isolation
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect, text

revision = "0004_spatial_integrity"
down_revision = "0003_jurisdiction_isolation"
branch_labels = None
depends_on = None


def _named_constraints(table: str) -> set[str]:
    inspector = inspect(op.get_bind())
    return {
        item.get("name")
        for kind in (inspector.get_check_constraints, inspector.get_unique_constraints, inspector.get_foreign_keys)
        for item in kind(table)
    }


def _add_column_if_missing(table: str, column: sa.Column) -> None:
    if column.name not in {item["name"] for item in inspect(op.get_bind()).get_columns(table)}:
        op.add_column(table, column)


def _add_constraints(table: str, constraints: list[sa.Constraint]) -> None:
    present = _named_constraints(table)
    missing = [constraint for constraint in constraints if constraint.name not in present]
    if not missing:
        return
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(table) as batch:
            for constraint in missing:
                if isinstance(constraint, sa.ForeignKeyConstraint):
                    local_columns = [str(column) for column in constraint._pending_colargs]
                    elements = list(constraint.elements)
                    targets = [element.target_fullname.split(".") for element in elements]
                    batch.create_foreign_key(constraint.name, targets[0][-2], local_columns, [target[-1] for target in targets], ondelete=constraint.ondelete)
                elif isinstance(constraint, sa.UniqueConstraint):
                    batch.create_unique_constraint(constraint.name, [str(column) for column in constraint._pending_colargs])
                elif isinstance(constraint, sa.CheckConstraint):
                    batch.create_check_constraint(constraint.name, str(constraint.sqltext))
    else:
        for constraint in missing:
            if isinstance(constraint, sa.ForeignKeyConstraint):
                local_columns = [str(column) for column in constraint._pending_colargs]
                elements = list(constraint.elements)
                targets = [element.target_fullname.split(".") for element in elements]
                op.create_foreign_key(constraint.name, table, targets[0][-2], local_columns, [target[-1] for target in targets], ondelete=constraint.ondelete)
            elif isinstance(constraint, sa.UniqueConstraint):
                op.create_unique_constraint(constraint.name, table, [str(column) for column in constraint._pending_colargs])
            elif isinstance(constraint, sa.CheckConstraint):
                op.create_check_constraint(constraint.name, table, str(constraint.sqltext))


def upgrade() -> None:
    bind = op.get_bind()
    _add_column_if_missing("assignments", sa.Column("field_worker_user_id", sa.Uuid(), nullable=True))
    assignments = sa.table("assignments", sa.column("field_worker_id"), sa.column("field_worker_user_id"))
    workers = sa.table("field_workers", sa.column("id"), sa.column("user_id"))
    bind.execute(assignments.update().where(assignments.c.field_worker_user_id.is_(None)).values(field_worker_user_id=sa.select(workers.c.user_id).where(workers.c.id == assignments.c.field_worker_id).scalar_subquery()))
    if bind.execute(sa.select(assignments.c.field_worker_id).where(assignments.c.field_worker_user_id.is_(None)).limit(1)).first():
        raise RuntimeError("Cannot add worker ownership constraint: an assignment references a missing field worker.")
    if "ix_assignments_field_worker_user_id" not in {item["name"] for item in inspect(bind).get_indexes("assignments")}:
        op.create_index("ix_assignments_field_worker_user_id", "assignments", ["field_worker_user_id"])
    if bind.dialect.name == "sqlite":
        column_info = next(item for item in inspect(bind).get_columns("assignments") if item["name"] == "field_worker_user_id")
        if column_info["nullable"]:
            with op.batch_alter_table("assignments") as batch:
                batch.alter_column("field_worker_user_id", existing_type=sa.Uuid(), nullable=False)
    else:
        op.alter_column("assignments", "field_worker_user_id", existing_type=sa.Uuid(), nullable=False)

    coordinate_violations = (
        ("complaints", "SELECT id FROM complaints WHERE (latitude IS NULL) <> (longitude IS NULL) OR latitude < -90 OR latitude > 90 OR longitude < -180 OR longitude > 180 LIMIT 1"),
        ("infrastructure_assets", "SELECT id FROM infrastructure_assets WHERE (latitude IS NULL) <> (longitude IS NULL) OR latitude < -90 OR latitude > 90 OR longitude < -180 OR longitude > 180 LIMIT 1"),
    )
    for table, query in coordinate_violations:
        row = bind.execute(text(query)).first()
        if row:
            raise RuntimeError(f"Cannot add coordinate constraints: {table} contains an invalid coordinate pair/range (record {row[0]}). Reconcile the source coordinates, then retry.")

    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        # The coordinate fields are the write source of truth; repair old WKT
        # values before constraints/indexed queries depend on point consistency.
        op.execute(text("UPDATE complaints SET location_geom = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326) WHERE latitude IS NOT NULL AND longitude IS NOT NULL AND (location_geom IS NULL OR ST_X(location_geom) IS DISTINCT FROM longitude OR ST_Y(location_geom) IS DISTINCT FROM latitude)"))
        op.execute(text("UPDATE infrastructure_assets SET location_geom = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326) WHERE latitude IS NOT NULL AND longitude IS NOT NULL AND (location_geom IS NULL OR ST_X(location_geom) IS DISTINCT FROM longitude OR ST_Y(location_geom) IS DISTINCT FROM latitude)"))

    violations = (
        ("assignments", "SELECT a.id FROM assignments a JOIN complaints c ON c.id = a.complaint_id WHERE a.jurisdiction_id IS NOT NULL AND c.jurisdiction_id IS NOT NULL AND a.jurisdiction_id <> c.jurisdiction_id LIMIT 1"),
        ("maintenance_records", "SELECT m.id FROM maintenance_records m JOIN infrastructure_assets a ON a.id = m.asset_id WHERE m.jurisdiction_id IS NOT NULL AND a.jurisdiction_id IS NOT NULL AND m.jurisdiction_id <> a.jurisdiction_id LIMIT 1"),
        ("water_quality_records", "SELECT q.id FROM water_quality_records q JOIN infrastructure_assets a ON a.id = q.asset_id WHERE q.jurisdiction_id IS NOT NULL AND a.jurisdiction_id IS NOT NULL AND q.jurisdiction_id <> a.jurisdiction_id LIMIT 1"),
    )
    for table, query in violations:
        row = bind.execute(text(query)).first()
        if row:
            raise RuntimeError(f"Cannot add jurisdiction integrity constraints: {table} contains a cross-jurisdiction reference (record {row[0]}). Reconcile it with an authoritative mapping, then retry.")

    _add_constraints("complaints", [
        sa.UniqueConstraint("id", "jurisdiction_id", name="uq_complaints_id_jurisdiction"),
        sa.CheckConstraint("(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)", name="ck_complaints_coordinate_pair"),
        sa.CheckConstraint("latitude IS NULL OR latitude BETWEEN -90 AND 90", name="ck_complaints_latitude_range"),
        sa.CheckConstraint("longitude IS NULL OR longitude BETWEEN -180 AND 180", name="ck_complaints_longitude_range"),
    ])
    _add_constraints("infrastructure_assets", [
        sa.UniqueConstraint("id", "jurisdiction_id", name="uq_assets_id_jurisdiction"),
        sa.CheckConstraint("(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)", name="ck_assets_coordinate_pair"),
        sa.CheckConstraint("latitude IS NULL OR latitude BETWEEN -90 AND 90", name="ck_assets_latitude_range"),
        sa.CheckConstraint("longitude IS NULL OR longitude BETWEEN -180 AND 180", name="ck_assets_longitude_range"),
    ])
    _add_constraints("field_workers", [
        sa.UniqueConstraint("id", "user_id", name="uq_field_workers_id_user"),
    ])
    _add_constraints("assignments", [
        sa.ForeignKeyConstraint(["complaint_id", "jurisdiction_id"], ["complaints.id", "complaints.jurisdiction_id"], name="fk_assignments_complaint_jurisdiction", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["field_worker_id", "field_worker_user_id"], ["field_workers.id", "field_workers.user_id"], name="fk_assignments_worker_user", ondelete="RESTRICT"),
    ])
    _add_constraints("maintenance_records", [
        sa.ForeignKeyConstraint(["asset_id", "jurisdiction_id"], ["infrastructure_assets.id", "infrastructure_assets.jurisdiction_id"], name="fk_maintenance_asset_jurisdiction", ondelete="RESTRICT"),
    ])
    _add_constraints("water_quality_records", [
        sa.ForeignKeyConstraint(["asset_id", "jurisdiction_id"], ["infrastructure_assets.id", "infrastructure_assets.jurisdiction_id"], name="fk_quality_asset_jurisdiction", ondelete="RESTRICT"),
    ])

    if bind.dialect.name == "postgresql":
        indexes = {item["name"] for item in inspect(bind).get_indexes("complaints")}
        if "ix_complaints_location_geom" not in indexes:
            op.create_index("ix_complaints_location_geom", "complaints", ["location_geom"], postgresql_using="gist")
        indexes = {item["name"] for item in inspect(bind).get_indexes("infrastructure_assets")}
        if "ix_assets_location_geom" not in indexes:
            op.create_index("ix_assets_location_geom", "infrastructure_assets", ["location_geom"], postgresql_using="gist")
        op.execute("""
            CREATE OR REPLACE FUNCTION jalrakshak_sync_point_from_coordinates() RETURNS trigger AS $$
            BEGIN
                IF NEW.latitude IS NULL OR NEW.longitude IS NULL THEN
                    NEW.location_geom := NULL;
                ELSE
                    NEW.location_geom := ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326);
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql
        """)
        for table in ("complaints", "infrastructure_assets"):
            trigger = f"trg_{table}_sync_location_geom"
            op.execute(f"DROP TRIGGER IF EXISTS {trigger} ON {table}")
            op.execute(f"CREATE TRIGGER {trigger} BEFORE INSERT OR UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION jalrakshak_sync_point_from_coordinates()")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in ("complaints", "infrastructure_assets"):
            op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_sync_location_geom ON {table}")
        op.execute("DROP FUNCTION IF EXISTS jalrakshak_sync_point_from_coordinates()")
    constraints = {
        "water_quality_records": [("fk_quality_asset_jurisdiction", "foreignkey")],
        "maintenance_records": [("fk_maintenance_asset_jurisdiction", "foreignkey")],
        "assignments": [("fk_assignments_worker_user", "foreignkey"), ("fk_assignments_complaint_jurisdiction", "foreignkey")],
        "field_workers": [("uq_field_workers_id_user", "unique")],
        "infrastructure_assets": [
            ("ck_assets_longitude_range", "check"), ("ck_assets_latitude_range", "check"),
            ("ck_assets_coordinate_pair", "check"), ("uq_assets_id_jurisdiction", "unique"),
        ],
        "complaints": [
            ("ck_complaints_longitude_range", "check"), ("ck_complaints_latitude_range", "check"),
            ("ck_complaints_coordinate_pair", "check"), ("uq_complaints_id_jurisdiction", "unique"),
        ],
    }
    for table, items in constraints.items():
        present = _named_constraints(table)
        items = [(name, kind) for name, kind in items if name in present]
        if not items:
            continue
        if bind.dialect.name == "sqlite":
            with op.batch_alter_table(table) as batch:
                for name, kind in items:
                    batch.drop_constraint(name, type_=kind)
        else:
            for name, _ in items:
                op.drop_constraint(name, table, type_=dict(items)[name])
    if "ix_assignments_field_worker_user_id" in {item["name"] for item in inspect(bind).get_indexes("assignments")}:
        op.drop_index("ix_assignments_field_worker_user_id", table_name="assignments")
    if "field_worker_user_id" in {item["name"] for item in inspect(bind).get_columns("assignments")}:
        if bind.dialect.name == "sqlite":
            with op.batch_alter_table("assignments") as batch:
                batch.drop_column("field_worker_user_id")
        else:
            op.drop_column("assignments", "field_worker_user_id")
