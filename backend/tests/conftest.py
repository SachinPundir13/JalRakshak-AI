import os
import tempfile
from io import BytesIO

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-with-more-than-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("UPLOAD_DIR", os.path.join(tempfile.gettempdir(), "jalrakshak-api-test-uploads"))
# Keep API tests deterministic even when the developer's private .env targets
# the local DEMO Ward instead of the test fixture's legacy Delhi jurisdiction.
os.environ["DEFAULT_JURISDICTION"] = "Delhi"

import pytest
from PIL import Image
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app
from app.models.entities import Jurisdiction


@pytest.fixture()
def client():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    with TestingSession.begin() as setup_db:
        setup_db.add(Jurisdiction(code="legacy-delhi", name="Delhi", level="legacy"))

    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def file_backed_client(tmp_path):
    """Separate SQLite connections for concurrency tests (unlike StaticPool)."""
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'concurrency.sqlite3'}", connect_args={"check_same_thread": False, "timeout": 10})
    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    with TestingSession.begin() as setup_db:
        setup_db.add(Jurisdiction(code="legacy-delhi", name="Delhi", level="legacy"))

    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def register(client: TestClient, email="citizen@example.in", password="secure-password-123"):
    response = client.post("/api/v1/auth/register", json={"full_name": "Ananya Sharma", "email": email, "phone": "+919876543210", "password": password})
    assert response.status_code == 201, response.text
    return response.json()


def login(client: TestClient, email="citizen@example.in", password="secure-password-123"):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def png_fixture_bytes():
    output = BytesIO()
    Image.new("RGB", (40, 40), color=(15, 120, 130)).save(output, format="PNG")
    return output.getvalue()
