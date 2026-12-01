"""Opt-in LOCAL demo accounts for a private development database.

Creates one demo ward (with its State > District > Municipality parents), one department and three sign-in
accounts (citizen, field worker, department administrator) that share a well-known demo password.

Safety rules (enforced in code, not just documentation):
  * ENVIRONMENT must be exactly development/dev/local.
  * The database must be SQLite or PostgreSQL on localhost/127.0.0.1/::1.
  * An existing account is never modified; passwords are never reset.
  * The shared demo password is public by design. Never reuse it anywhere else.

Run from backend/:   python -m app.seed_demo_users --local-demo
"""
from __future__ import annotations

import argparse
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.models.entities import Department, DepartmentJurisdiction, FieldWorker, Jurisdiction, User, UserJurisdiction, UserRole

DEMO_PASSWORD = "JalRakshak-Demo-2026!"
DEMO_WARD_CODE = "demo-ward"
DEMO_DEPARTMENT_CODE = "demo-dept"
DEMO_DEPARTMENT_NAME = "Demo Water Department"
DEMO_USERS = [
    ("Sachin Pundir", "citizen.demo@example.com", UserRole.CITIZEN),
    ("Demo Field Worker", "worker.demo@example.com", UserRole.FIELD_WORKER),
    ("Demo Department Admin", "admin.demo@example.com", UserRole.DEPARTMENT_ADMIN),
]
_LOCAL_ENVIRONMENTS = {"development", "dev", "local"}
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def assert_local_demo_environment(environment: str, database_url: str) -> None:
    if environment.strip().lower() not in _LOCAL_ENVIRONMENTS:
        raise SystemExit(f"Refusing: ENVIRONMENT is '{environment}'. Demo accounts are only for a development environment.")
    parsed = urlparse(database_url)
    if parsed.scheme.startswith("sqlite"):
        return
    if (parsed.hostname or "").lower() not in _LOCAL_HOSTS:
        raise SystemExit("Refusing: the database is not on localhost. Demo accounts are only for a private local database.")


def _get_or_create_jurisdiction(db: Session, code: str, name: str, level: str, parent: Jurisdiction | None) -> Jurisdiction:
    found = db.scalar(select(Jurisdiction).where(Jurisdiction.code == code))
    if found:
        return found
    created = Jurisdiction(code=code, name=name, level=level, parent_id=parent.id if parent else None, is_active=True)
    db.add(created)
    db.flush()
    return created


def _free_employee_code(db: Session) -> str:
    """An older demo worker may already hold DEMO-FW-001; pick the first unused code instead."""
    number = 1
    while db.scalar(select(FieldWorker.id).where(FieldWorker.employee_code == f"DEMO-FW-{number:03d}")):
        number += 1
    return f"DEMO-FW-{number:03d}"


def seed(db: Session) -> dict:
    """Create the demo scope and accounts if missing. Returns {'created': [...], 'skipped': [...]}."""
    state = _get_or_create_jurisdiction(db, "demo-state", "Delhi (demo)", "state", None)
    district = _get_or_create_jurisdiction(db, "demo-district", "New Delhi (demo)", "district", state)
    municipality = _get_or_create_jurisdiction(db, "demo-municipality", "Municipality (demo)", "municipality", district)
    ward = _get_or_create_jurisdiction(db, DEMO_WARD_CODE, "Dwarka Ward (demo)", "ward", municipality)

    department = db.scalar(select(Department).where((Department.code == DEMO_DEPARTMENT_CODE) | (func.lower(Department.name) == DEMO_DEPARTMENT_NAME.lower())))
    if not department:
        department = Department(code=DEMO_DEPARTMENT_CODE, name=DEMO_DEPARTMENT_NAME, is_active=True)
        db.add(department)
        db.flush()
    if not db.get(DepartmentJurisdiction, (department.id, ward.id)):
        db.add(DepartmentJurisdiction(department_id=department.id, jurisdiction_id=ward.id))

    created, skipped = [], []
    for full_name, email, role in DEMO_USERS:
        if db.scalar(select(User).where(func.lower(User.email) == email)):
            skipped.append(email)
            continue
        is_staff = role in (UserRole.FIELD_WORKER, UserRole.DEPARTMENT_ADMIN)
        user = User(full_name=full_name, email=email, password_hash=hash_password(DEMO_PASSWORD), role=role,
                    department=department.name if is_staff else None, department_id=department.id if is_staff else None,
                    jurisdiction=ward.name, is_active=True, is_verified=True)
        db.add(user)
        db.flush()
        db.add(UserJurisdiction(user_id=user.id, jurisdiction_id=ward.id, is_primary=True))
        if role == UserRole.FIELD_WORKER:
            db.add(FieldWorker(user_id=user.id, employee_code=_free_employee_code(db), zone=ward.name, availability="available"))
        created.append(email)
    db.commit()
    return {"created": created, "skipped": skipped}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--local-demo", action="store_true", help="confirm this is a private local demo database")
    parser.add_argument("--list", action="store_true", help="read-only: list existing accounts (role, email, name, active); no passwords exist to show")
    args = parser.parse_args(argv)
    if not args.local_demo:
        raise SystemExit("Add --local-demo to confirm this is a private local demo database.")
    assert_local_demo_environment(settings.environment, settings.database_url)
    from app.db import SessionLocal
    if args.list:
        with SessionLocal() as db:
            for user in db.scalars(select(User).order_by(User.role, User.email).limit(200)):
                print(f"{user.role.value:17s} {user.email:36s} {user.full_name:28s} active={user.is_active}")
        return 0
    try:
        with SessionLocal() as db:
            result = seed(db)
    except IntegrityError as exc:
        raise SystemExit("Nothing was changed: a unique value already exists in this database "
                         f"({str(exc.orig).splitlines()[0]}). Run again with --list to see existing accounts.") from None
    print("Demo accounts (LOCAL ONLY, shared demo password):")
    for _, email, role in DEMO_USERS:
        state = "created" if email in result["created"] else "already existed (unchanged)"
        print(f"  {role.value:17s} {email:28s} {state}")
    print(f"  password: {DEMO_PASSWORD}")
    print(f"\nFor new citizen sign-ups, set DEFAULT_JURISDICTION={DEMO_WARD_CODE} in backend/.env and restart the API.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
