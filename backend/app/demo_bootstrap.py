"""Explicit, additive bootstrap for the local JalRakshak interview demo.

This command is intentionally separate from application startup. It creates
only DEMO-scoped records, requires a local development database and an explicit
operator opt-in, and never resets or updates existing accounts or data.
"""
from __future__ import annotations

import getpass
import os
import secrets
import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.db import SessionLocal
from app.models.entities import (
    Assignment,
    Complaint,
    ComplaintStatus,
    Department,
    DepartmentJurisdiction,
    FieldWorker,
    InfrastructureAsset,
    Jurisdiction,
    MaintenanceRecord,
    Priority,
    User,
    UserJurisdiction,
    UserRole,
    WaterQualityRecord,
)


@dataclass(frozen=True)
class DemoAccountInput:
    email: str
    password: str | None = None


DEFAULT_EMAILS = {
    "super_admin": "demo.superadmin@example.in",
    "department_admin": "demo.admin@example.in",
    "field_worker": "demo.worker@example.in",
    "citizen": "demo.citizen@example.in",
}

_ROLE_CONFIG = {
    "super_admin": (UserRole.SUPER_ADMIN, "DEMO Super Administrator"),
    "department_admin": (UserRole.DEPARTMENT_ADMIN, "DEMO Department Administrator"),
    "field_worker": (UserRole.FIELD_WORKER, "DEMO Field Worker"),
    "citizen": (UserRole.CITIZEN, "DEMO Citizen"),
}


def _jurisdiction(
    db: Session, *, code: str, name: str, level: str, parent_id: object | None
) -> Jurisdiction:
    row = db.scalar(select(Jurisdiction).where(Jurisdiction.code == code))
    if row is not None:
        if row.name != name or row.level != level or row.parent_id != parent_id or not row.is_active:
            raise ValueError(f"Existing jurisdiction {code!r} conflicts with the expected DEMO hierarchy")
        return row
    sibling = db.scalar(
        select(Jurisdiction).where(Jurisdiction.parent_id == parent_id, Jurisdiction.name == name)
    )
    if sibling is not None:
        raise ValueError(f"Jurisdiction name {name!r} already exists under a different code")
    row = Jurisdiction(code=code, name=name, level=level, parent_id=parent_id, is_active=True)
    db.add(row)
    db.flush()
    return row


def _get_or_create_user(
    db: Session,
    *,
    key: str,
    account: DemoAccountInput,
    department: Department,
    ward: Jurisdiction,
    super_admin: User | None,
) -> User:
    role, full_name = _ROLE_CONFIG[key]
    email = account.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        if existing.role != role or not existing.is_active:
            raise ValueError(f"Existing account {email!r} has a conflicting role or is inactive; it was not changed")
        if key in {"department_admin", "field_worker", "citizen"}:
            expected_department = department.id if key in {"department_admin", "field_worker"} else None
            if existing.department_id != expected_department or existing.jurisdiction != ward.name:
                raise ValueError(f"Existing account {email!r} is outside the expected DEMO scope; it was not changed")
            memberships = set(
                db.scalars(select(UserJurisdiction.jurisdiction_id).where(UserJurisdiction.user_id == existing.id)).all()
            )
            if memberships != {ward.id}:
                raise ValueError(f"Existing account {email!r} has unexpected jurisdiction memberships; it was not changed")
        return existing

    if account.password is None or len(account.password) < 16 or len(account.password) > 128:
        raise ValueError(f"A new password of 16–128 characters is required for {key}")
    user = User(
        full_name=full_name,
        email=email,
        password_hash=hash_password(account.password),
        role=role,
        department=department.name if key in {"department_admin", "field_worker"} else None,
        department_id=department.id if key in {"department_admin", "field_worker"} else None,
        jurisdiction=ward.name if key != "super_admin" else None,
        is_verified=key in {"super_admin", "department_admin", "field_worker"},
    )
    db.add(user)
    db.flush()
    if key != "super_admin":
        db.add(
            UserJurisdiction(
                user_id=user.id,
                jurisdiction_id=ward.id,
                assigned_by_id=super_admin.id if super_admin else None,
                is_primary=True,
            )
        )
        db.flush()
    return user


def provision_demo_environment(
    db: Session, accounts: dict[str, DemoAccountInput]
) -> dict[str, object]:
    """Create/validate the DEMO hierarchy, role accounts and synthetic fixtures.

    The caller owns the transaction. Existing non-DEMO records are never
    modified; conflicting DEMO identifiers stop the operation.
    """
    if set(accounts) != set(_ROLE_CONFIG):
        raise ValueError("Provide credentials for super_admin, department_admin, field_worker, and citizen")
    emails = [accounts[key].email.strip().casefold() for key in _ROLE_CONFIG]
    if len(set(emails)) != len(emails):
        raise ValueError("Each DEMO role must use a different email address")
    for email in emails:
        try:
            TypeAdapter(EmailStr).validate_python(email)
        except ValidationError as exc:
            raise ValueError("A valid email is required for each DEMO account") from exc
    supplied_passwords = [accounts[key].password for key in _ROLE_CONFIG if accounts[key].password]
    if len(supplied_passwords) != len(set(supplied_passwords)):
        raise ValueError("Use a different password for each newly created DEMO account")

    state = _jurisdiction(db, code="demo-state", name="DEMO State", level="state", parent_id=None)
    district = _jurisdiction(db, code="demo-district", name="DEMO District", level="district", parent_id=state.id)
    municipality = _jurisdiction(
        db, code="demo-municipality", name="DEMO Municipality", level="municipality", parent_id=district.id
    )
    ward = _jurisdiction(db, code="demo-ward", name="DEMO Ward", level="ward", parent_id=municipality.id)

    if settings.default_jurisdiction.strip().casefold() not in {"demo-ward", "demo ward"}:
        raise ValueError("Set DEFAULT_JURISDICTION=demo-ward before starting the demo API")
    configured_matches = db.scalars(
        select(Jurisdiction).where(
            Jurisdiction.is_active.is_(True),
            (Jurisdiction.name.ilike(settings.default_jurisdiction.strip()))
            | (Jurisdiction.code.ilike(settings.default_jurisdiction.strip())),
        )
    ).all()
    if len(configured_matches) != 1 or configured_matches[0].id != ward.id:
        raise ValueError("DEFAULT_JURISDICTION must resolve uniquely to the active DEMO Ward")

    department = db.scalar(select(Department).where(Department.code == "demo-water-board"))
    if department is None:
        if db.scalar(select(Department).where(Department.name == "DEMO Water Board")):
            raise ValueError("DEMO Water Board name is already used by a different department code")
        department = Department(code="demo-water-board", name="DEMO Water Board", is_active=True)
        db.add(department)
        db.flush()
    elif department.name != "DEMO Water Board" or not department.is_active:
        raise ValueError("Existing DEMO department conflicts with the expected configuration")
    link = db.get(DepartmentJurisdiction, (department.id, ward.id))
    if link is None:
        db.add(DepartmentJurisdiction(department_id=department.id, jurisdiction_id=ward.id))
        db.flush()

    super_admin = _get_or_create_user(
        db, key="super_admin", account=accounts["super_admin"], department=department, ward=ward, super_admin=None
    )
    admin = _get_or_create_user(
        db, key="department_admin", account=accounts["department_admin"], department=department, ward=ward, super_admin=super_admin
    )
    worker_user = _get_or_create_user(
        db, key="field_worker", account=accounts["field_worker"], department=department, ward=ward, super_admin=super_admin
    )
    citizen = _get_or_create_user(
        db, key="citizen", account=accounts["citizen"], department=department, ward=ward, super_admin=super_admin
    )

    worker = db.scalar(select(FieldWorker).where(FieldWorker.user_id == worker_user.id))
    if worker is None:
        employee_conflict = db.scalar(select(FieldWorker).where(FieldWorker.employee_code == "DEMO-FW-001"))
        if employee_conflict is not None:
            raise ValueError("DEMO field-worker employee code is already assigned to another account")
        worker = FieldWorker(user_id=worker_user.id, employee_code="DEMO-FW-001", zone="DEMO Ward")
        db.add(worker)
        db.flush()
    elif worker.employee_code != "DEMO-FW-001" or worker.zone != "DEMO Ward":
        raise ValueError("Existing DEMO field-worker profile conflicts with the expected setup")

    now = datetime.now(timezone.utc)
    address = "DEMO Ward, Delhi (synthetic demonstration location)"
    asset_specs = [
        ("DEMO-PIPE-001", "DEMO Distribution Pipeline", "pipeline", 28.6139, 77.2090),
        ("DEMO-TAP-001", "DEMO Public Water Tap", "public_tap", 28.6150, 77.2102),
        ("DEMO-VALVE-001", "DEMO Isolation Valve", "valve", 28.6128, 77.2079),
    ]
    assets: dict[str, InfrastructureAsset] = {}
    for code, name, asset_type, latitude, longitude in asset_specs:
        asset = db.scalar(select(InfrastructureAsset).where(InfrastructureAsset.asset_code == code))
        if asset is None:
            asset = InfrastructureAsset(
                asset_code=code, name=name, asset_type=asset_type, address=address,
                latitude=latitude, longitude=longitude, location_geom=f"POINT({longitude} {latitude})",
                jurisdiction=ward.name, jurisdiction_id=ward.id, status="attention",
                is_synthetic=True,
            )
            db.add(asset)
            db.flush()
        elif not asset.is_synthetic or asset.jurisdiction_id != ward.id:
            raise ValueError(f"Existing asset {code!r} conflicts with the DEMO scope; it was not changed")
        assets[code] = asset

    complaint_specs = [
        ("JR-DEMO-SUBMITTED", "DEMO leakage report awaiting review", "leakage", ComplaintStatus.SUBMITTED, Priority.HIGH, 28.6142, 77.2094, None),
        ("JR-DEMO-ASSIGNED", "DEMO broken tap inspection", "broken_public_tap", ComplaintStatus.ASSIGNED, Priority.MEDIUM, 28.6152, 77.2105, None),
        ("JR-DEMO-RESOLVED", "DEMO pipeline repair completed", "damaged_pipeline", ComplaintStatus.RESOLVED, Priority.MEDIUM, 28.6129, 77.2081, now - timedelta(days=1)),
    ]
    complaints: dict[str, Complaint] = {}
    for public_id, title, category, status, priority, latitude, longitude, resolved_at in complaint_specs:
        complaint = db.scalar(select(Complaint).where(Complaint.public_id == public_id))
        if complaint is None:
            complaint = Complaint(
                public_id=public_id, reporter_id=citizen.id, title=title,
                description="[SYNTHETIC DEMO] Example record for local portfolio workflows; not an official report.",
                category=category, priority=priority, status=status, address=address,
                latitude=latitude, longitude=longitude,
                location_geom=f"POINT({longitude} {latitude})", area="DEMO Ward",
                is_synthetic=True, jurisdiction=ward.name, jurisdiction_id=ward.id,
                resolution_notes=("[SYNTHETIC DEMO] Example maintenance resolution; no real repair is asserted." if resolved_at else None),
                created_at=now - timedelta(days=2 if resolved_at else 0),
                updated_at=now, resolved_at=resolved_at,
            )
            db.add(complaint)
            db.flush()
        elif not complaint.is_synthetic or complaint.jurisdiction_id != ward.id or complaint.reporter_id != citizen.id:
            raise ValueError(f"Existing complaint {public_id!r} conflicts with the DEMO scope; it was not changed")
        complaints[public_id] = complaint

    assigned_complaint = complaints["JR-DEMO-ASSIGNED"]
    assignment = db.scalar(
        select(Assignment).where(
            Assignment.complaint_id == assigned_complaint.id,
            Assignment.field_worker_user_id == worker_user.id,
        )
    )
    if assignment is None and assigned_complaint.status not in {ComplaintStatus.RESOLVED, ComplaintStatus.REJECTED}:
        db.add(Assignment(
            complaint_id=assigned_complaint.id, jurisdiction_id=ward.id,
            field_worker_id=worker.id, field_worker_user_id=worker_user.id,
            assigned_by_id=admin.id, notes="[SYNTHETIC DEMO] Initial sample assignment.",
        ))

    quality_specs = [
        ("quality-older", assets["DEMO-PIPE-001"], now - timedelta(days=2), 7.1, 1.2, 0.25, 238.0),
        ("quality-latest", assets["DEMO-PIPE-001"], now - timedelta(hours=3), 7.3, 1.0, 0.28, 242.0),
    ]
    for marker, asset, sampled_at, ph, turbidity, chlorine, tds in quality_specs:
        note_marker = f"DEMO_BOOTSTRAP:{marker}"
        found = db.scalar(select(WaterQualityRecord.id).where(WaterQualityRecord.notes.startswith(note_marker)))
        if found is None:
            db.add(WaterQualityRecord(
                asset_id=asset.id, recorded_by_id=worker_user.id,
                jurisdiction=ward.name, jurisdiction_id=ward.id,
                location=address, ph=ph, turbidity_ntu=turbidity,
                chlorine_mg_l=chlorine, tds_mg_l=tds, source="synthetic_demo",
                notes=note_marker + " — illustrative values only; not sensor readings or a safety determination.",
                sampled_at=sampled_at,
            ))

    maintenance_marker = "DEMO_BOOTSTRAP:maintenance"
    if db.scalar(select(MaintenanceRecord.id).where(MaintenanceRecord.summary == maintenance_marker)) is None:
        db.add(MaintenanceRecord(
            asset_id=assets["DEMO-PIPE-001"].id, jurisdiction_id=ward.id,
            complaint_id=complaints["JR-DEMO-RESOLVED"].id,
            performed_by_id=worker_user.id, summary=maintenance_marker,
            details="[SYNTHETIC DEMO] Example maintenance history; no real work is asserted.",
            performed_at=now - timedelta(days=1), is_synthetic=True,
        ))

    db.flush()
    return {
        "jurisdiction_id": ward.id,
        "department_id": department.id,
        "user_ids": {key: db_user.id for key, db_user in {
            "super_admin": super_admin, "department_admin": admin,
            "field_worker": worker_user, "citizen": citizen,
        }.items()},
        "field_worker_id": worker.id,
        "created_demo_complaints": list(complaints),
    }


def _prompt_email(key: str) -> str:
    default = DEFAULT_EMAILS[key]
    value = input(f"{key.replace('_', ' ').title()} email [{default}]: ").strip()
    return value or default


def _prompt_account(key: str) -> DemoAccountInput:
    email = _prompt_email(key).lower()
    with SessionLocal() as db:
        existing = db.scalar(select(User.id).where(User.email == email))
    if existing is not None:
        print("  Existing account found; bootstrap will validate it and will not reset its password.")
        return DemoAccountInput(email=email)
    password = getpass.getpass(f"New password for {email} (16+ characters; hidden): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords did not match. No demo data was written.")
    if len(password) < 16 or len(password) > 128:
        raise SystemExit("Use a unique password between 16 and 128 characters. No demo data was written.")
    return DemoAccountInput(email=email, password=password)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an additive, local-only JalRakshak DEMO environment.")
    parser.add_argument(
        "--generate-credentials-file",
        type=Path,
        help="Generate unique local account passwords and save them to a new ignored file (never overwrites).",
    )
    args = parser.parse_args()
    url = urlparse(settings.database_url)
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if os.getenv("JALRAKSHAK_LOCAL_DEMO_BOOTSTRAP", "").strip().lower() != "true":
        raise SystemExit("Explicit opt-in required: set JALRAKSHAK_LOCAL_DEMO_BOOTSTRAP=true for this command only.")
    if settings.environment.strip().lower() not in {"development", "local"}:
        raise SystemExit("Demo bootstrap is disabled outside development/local environments.")
    if url.hostname not in local_hosts or not url.path.lstrip("/").endswith(("jalrakshak_dev", "_demo")):
        raise SystemExit("Demo bootstrap only accepts a local jalrakshak_dev or *_demo database.")
    if settings.default_jurisdiction.strip().casefold() not in {"demo-ward", "demo ward"}:
        raise SystemExit("Set DEFAULT_JURISDICTION=demo-ward in backend/.env before bootstrapping.")

    with engine_connection() as connection:
        revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
        if revision != "0009_dataset_governance":
            raise SystemExit("Apply the existing Alembic migrations through 0009 before bootstrapping; no schema was changed.")

    generated_file: Path | None = None
    accounts: dict[str, DemoAccountInput] = {}
    if args.generate_credentials_file:
        generated_file = args.generate_credentials_file.resolve()
        if generated_file.exists():
            raise SystemExit("Credentials file already exists; it was not overwritten. Use hidden prompts instead.")
        with SessionLocal() as db:
            existing = [
                key for key, email in DEFAULT_EMAILS.items()
                if db.scalar(select(User.id).where(User.email == email)) is not None
            ]
        if existing:
            raise SystemExit("Default DEMO accounts already exist; use their current passwords. No credentials file was created.")
        accounts = {
            key: DemoAccountInput(email=DEFAULT_EMAILS[key], password=secrets.token_urlsafe(24))
            for key in _ROLE_CONFIG
        }
        generated_file.parent.mkdir(parents=True, exist_ok=True)
        with generated_file.open("x", encoding="utf-8", newline="\n") as output:
            output.write("PRIVATE LOCAL DEMO CREDENTIALS — keep out of source control and do not share.\n")
            for key in _ROLE_CONFIG:
                output.write(f"{key}\nemail={accounts[key].email}\npassword={accounts[key].password}\n\n")
        try:
            os.chmod(generated_file, 0o600)
        except OSError:
            pass  # Windows permissions inherit from the parent directory.
    else:
        for key in _ROLE_CONFIG:
            accounts[key] = _prompt_account(key)
    provided_passwords = [account.password for account in accounts.values() if account.password]
    if len(set(provided_passwords)) != len(provided_passwords):
        if generated_file:
            generated_file.unlink(missing_ok=True)
        raise SystemExit("Each DEMO account must use a different password. No demo data was written.")

    try:
        with SessionLocal.begin() as db:
            result = provision_demo_environment(db, accounts)
    except Exception:
        if generated_file:
            generated_file.unlink(missing_ok=True)
        raise
    print("Local DEMO environment is ready; no existing records were reset or overwritten.")
    print(f"Jurisdiction: State > District > Municipality > Ward (DEMO; {result['jurisdiction_id']})")
    print(f"Department: DEMO Water Board ({result['department_id']})")
    print("Accounts: " + ", ".join(f"{key}={accounts[key].email}" for key in _ROLE_CONFIG))
    if generated_file:
        print(f"Generated passwords were saved to {generated_file}; the command did not print them.")
    print("Sample records are explicitly synthetic. The vision endpoint remains prediction-free unless an approved model is configured.")


def engine_connection():
    """Small context wrapper keeps the import side-effect-free for test use."""
    from app.db import engine

    return engine.connect()


if __name__ == "__main__":
    main()
