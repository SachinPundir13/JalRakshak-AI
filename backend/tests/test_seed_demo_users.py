"""The demo-account seeder must be idempotent, role-correct, and refuse non-local or production use."""
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import verify_password
from app.db import Base
from app.core.security import hash_password
from app.models.entities import Department, FieldWorker, User, UserJurisdiction, UserRole
from app.seed_demo_users import DEMO_PASSWORD, DEMO_USERS, assert_local_demo_environment, seed


@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        yield session
    engine.dispose()


def test_seed_creates_scoped_role_correct_accounts_and_is_idempotent(db):
    first = seed(db)
    assert len(first["created"]) == 3 and not first["skipped"]
    users = {u.email: u for u in db.scalars(select(User))}
    assert users["citizen.demo@example.com"].full_name == "Sachin Pundir"
    assert users["citizen.demo@example.com"].role == UserRole.CITIZEN and users["citizen.demo@example.com"].department_id is None
    assert users["admin.demo@example.com"].role == UserRole.DEPARTMENT_ADMIN and users["admin.demo@example.com"].department_id
    assert db.scalar(select(FieldWorker).where(FieldWorker.user_id == users["worker.demo@example.com"].id))
    assert all(verify_password(DEMO_PASSWORD, u.password_hash) for u in users.values())
    assert len(db.scalars(select(UserJurisdiction)).all()) == 3
    assert not any(u.role == UserRole.SUPER_ADMIN for u in users.values())  # never a super-admin demo login
    second = seed(db)
    assert not second["created"] and len(second["skipped"]) == len(DEMO_USERS)


def test_seed_never_changes_an_existing_accounts_password(db):
    seed(db)
    admin = db.scalar(select(User).where(User.email == "admin.demo@example.com"))
    admin.password_hash = "unchanged-hash"
    db.commit()
    seed(db)
    assert db.scalar(select(User).where(User.email == "admin.demo@example.com")).password_hash == "unchanged-hash"


@pytest.mark.parametrize("environment", ["production", "prod", "staging", "stage", ""])
def test_refuses_non_development_environments(environment):
    with pytest.raises(SystemExit):
        assert_local_demo_environment(environment, "sqlite:///./x.db")


@pytest.mark.parametrize("url", ["postgresql+psycopg://u:p@db.internal.example:5432/x", "postgresql+psycopg://u:p@10.0.0.5/x"])
def test_refuses_non_local_databases(url):
    with pytest.raises(SystemExit):
        assert_local_demo_environment("development", url)


@pytest.mark.parametrize("url", ["sqlite+pysqlite:///./demo.sqlite3", "postgresql+psycopg://u:p@localhost:5432/x", "postgresql+psycopg://u:p@127.0.0.1/x"])
def test_allows_local_development_databases(url):
    assert_local_demo_environment("development", url)


def test_seed_survives_leftover_demo_data_from_earlier_work(db):
    """Regression: a real database already had a worker with DEMO-FW-001 and a same-named department."""
    old_user = User(full_name="Old Demo Worker", email="old.worker@example.in", password_hash=hash_password("old-password-123"),
                    role=UserRole.FIELD_WORKER, is_verified=True)
    db.add_all([old_user, Department(code="legacy-demo", name="Demo Water Department", is_active=True)])
    db.flush()
    db.add(FieldWorker(user_id=old_user.id, employee_code="DEMO-FW-001", zone="DEMO Ward"))
    db.commit()
    result = seed(db)
    assert len(result["created"]) == 3
    codes = sorted(w.employee_code for w in db.scalars(select(FieldWorker)))
    assert codes == ["DEMO-FW-001", "DEMO-FW-002"]                       # old worker untouched, new one gets a free code
    assert len(db.scalars(select(Department)).all()) == 1                # reused by name, not duplicated
    assert db.scalar(select(User).where(User.email == "old.worker@example.in")).full_name == "Old Demo Worker"
