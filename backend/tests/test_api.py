from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.models.entities import Department, DepartmentJurisdiction, FieldWorker, InfrastructureAsset, Jurisdiction, User, UserJurisdiction, UserRole
from app.core.security import hash_password
from app.db import get_db

from conftest import login, register, png_fixture_bytes


def test_health_and_swagger(client):
    assert client.get("/health").json()["status"] == "ok"
    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_readiness_returns_generic_unavailable_when_database_fails(client, monkeypatch):
    from app import main

    def fail_connect():
        raise OperationalError("connect", {}, RuntimeError("private database detail"))

    monkeypatch.setattr(main.engine, "connect", fail_connect)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    assert "private database detail" not in response.text


def test_vision_demo_mode_never_returns_a_mock_prediction(client):
    import cv2
    import numpy as np

    register(client)
    headers = login(client)
    ok, encoded = cv2.imencode(".png", np.zeros((64, 64, 3), dtype=np.uint8))
    assert ok
    status = client.get("/api/v1/vision/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["mode"] == "demo"
    response = client.post("/api/v1/vision/analyze", headers=headers, files={"file": ("pipe.png", encoded.tobytes(), "image/png")})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "demo_mode"
    assert result["predicted_category"] is None
    assert result["confidence"] is None
    assert result["human_review_required"] is False
    assert result["inference_timestamp"]
    assert result["image_quality"]["assessment_available"] is True
    assert "no trained model inference was performed" in result["explanation"].lower()
    invalid = client.post("/api/v1/vision/analyze", headers=headers, files={"file": ("fake.png", b"not an image", "image/png")})
    assert invalid.status_code == 415


def test_registration_login_and_duplicate_rejected(client):
    created = register(client)
    assert created["role"] == "citizen"
    assert client.post("/api/v1/auth/register", json={"full_name": "Duplicate User", "email": "citizen@example.in", "password": "secure-password-123"}).status_code == 409
    headers = login(client)
    assert client.get("/api/v1/auth/me", headers=headers).json()["email"] == "citizen@example.in"
    assert client.get("/api/v1/auth/me").status_code == 401
    tokens = client.post("/api/v1/auth/login", json={"email": "citizen@example.in", "password": "secure-password-123"}).json()
    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200 and refreshed.json()["access_token"]


def test_complaint_lifecycle_and_role_access(client):
    register(client)
    citizen = login(client)
    response = client.post("/api/v1/complaints", headers=citizen, json={"title": "Pipeline leakage by park", "description": "Water is flowing from a damaged pipe near the community park.", "category": "leakage", "priority": "high", "address": "Sector 21, Dwarka"})
    assert response.status_code == 201, response.text
    complaint = response.json()
    assert complaint["public_id"].startswith("JR-")
    assert client.get("/api/v1/complaints", headers=citizen).json()[0]["id"] == complaint["id"]
    assert client.patch(f"/api/v1/complaints/{complaint['id']}/status", headers=citizen, json={"status": "resolved"}).status_code == 403

    def db_override():
        yield from client.app.dependency_overrides[get_db]()

    # Provision a scoped department administrator directly as test setup.
    override = client.app.dependency_overrides[get_db]
    db = next(override())
    try:
        admin = User(full_name="Department Admin", email="admin@example.in", password_hash=hash_password("secure-password-123"), role=UserRole.DEPARTMENT_ADMIN, jurisdiction="Delhi")
        db.add(admin)
        db.commit()
    finally:
        db.close()
    # Auth tokens are issued after inserting the admin fixture.
    admin_headers = login(client, "admin@example.in")
    assert client.get("/api/v1/admin/analytics/summary", headers=admin_headers).status_code == 200


def test_quality_validation_and_analytics_rbac(client):
    register(client)
    citizen = login(client)
    assert client.get("/api/v1/admin/analytics/summary", headers=citizen).status_code == 403
    denied = client.post("/api/v1/auth/provision-user?role=department_admin", headers=citizen, json={"full_name":"Escalation User","email":"escalation@example.in","password":"secure-password-123"})
    assert denied.status_code == 403
    invalid = client.post("/api/v1/complaints", headers=citizen, json={"title": "Leak", "description": "Short", "category": "leak", "address": "Dwarka", "latitude": 28.5})
    assert invalid.status_code == 422


def test_gis_features_support_spatial_bounds_filters_and_area_statistics(client):
    register(client)
    citizen = login(client)
    created = client.post("/api/v1/complaints", headers=citizen, json={"title":"Visible pipe leak in Dwarka","description":"Water is flowing from a pipe joint near the park entrance.","category":"leakage","address":"Sector 21, Dwarka","area":"Dwarka","latitude":28.552,"longitude":77.058})
    assert created.status_code == 201, created.text
    response = client.get("/api/v1/gis/features?west=77.0&south=28.5&east=77.2&north=28.7&category=leakage&layers=incidents", headers=citizen)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["data_source"] == "operational_database"
    assert result["statistics"]["total_incidents"] == 1
    assert result["statistics"]["by_area"] == [{"name":"Dwarka","count":1}]
    assert result["features"][0]["latitude"] == 28.552
    assert result["features"][0]["is_synthetic"] is False
    outside = client.get("/api/v1/gis/features?west=72&south=18&east=73&north=20&layers=incidents", headers=citizen)
    assert outside.status_code == 200 and outside.json()["features"] == []
    invalid_bounds = client.get("/api/v1/gis/features?west=77&south=28&layers=incidents", headers=citizen)
    assert invalid_bounds.status_code == 422


def test_gis_nearby_uses_meter_radius_and_respects_citizen_scope(client):
    register(client, email="nearby-owner@example.in")
    owner = login(client, "nearby-owner@example.in")
    created = client.post("/api/v1/complaints", headers=owner, json={
        "title": "Nearby pipeline leak", "description": "Water is leaking beside the community water pipeline.",
        "category": "leakage", "address": "Sector 21, Dwarka", "latitude": 28.552, "longitude": 77.058,
    })
    assert created.status_code == 201, created.text
    other = client.post("/api/v1/auth/register", json={
        "full_name": "Other Reporter", "email": "nearby-other@example.in",
        "phone": "+919876543211", "password": "secure-password-123",
    })
    assert other.status_code == 201
    other_token = login(client, "nearby-other@example.in")
    second = client.post("/api/v1/complaints", headers=other_token, json={
        "title": "Private nearby report", "description": "This nearby report belongs to another citizen.",
        "category": "leakage", "address": "Sector 21, Dwarka", "latitude": 28.5521, "longitude": 77.0581,
    })
    assert second.status_code == 201, second.text
    response = client.get("/api/v1/gis/nearby?latitude=28.552&longitude=77.058&radius_m=100", headers=owner)
    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == [created.json()["id"]]
    assert response.json()[0]["distance_m"] == 0
    assert client.get("/api/v1/gis/nearby?latitude=28.552&longitude=77.058&radius_m=0", headers=owner).status_code == 422


def test_assignment_resolution_and_image_upload(client):
    register(client)
    citizen_headers = login(client)
    complaint = client.post("/api/v1/complaints", headers=citizen_headers, json={"title": "Main line damage", "description": "Visible water leak from a damaged distribution line.", "category": "leakage", "address": "Dwarka Sector 21"}).json()
    valid_image = client.post(f"/api/v1/complaints/{complaint['id']}/images", headers=citizen_headers, files={"file": ("test.png", png_fixture_bytes(), "image/png")})
    assert valid_image.status_code == 201, valid_image.text
    downloaded = client.get(f"/api/v1/complaints/{complaint['id']}/images/{valid_image.json()['id']}/file", headers=citizen_headers)
    assert downloaded.status_code == 200

    def setup_staff():
        yield from client.app.dependency_overrides[get_db]()

    db = next(client.app.dependency_overrides[get_db]())
    try:
        admin = User(full_name="Super Admin", email="root@example.in", password_hash=hash_password("secure-password-123"), role=UserRole.SUPER_ADMIN)
        worker_user = User(full_name="Rajesh Kumar", email="worker@example.in", password_hash=hash_password("secure-password-123"), role=UserRole.FIELD_WORKER, jurisdiction="Delhi")
        db.add_all([admin, worker_user]); db.flush()
        worker = FieldWorker(user_id=worker_user.id, employee_code="DJB-001", zone="Delhi")
        delhi = db.scalar(select(Jurisdiction).where(Jurisdiction.name == "Delhi"))
        db.add(UserJurisdiction(user_id=worker_user.id, jurisdiction_id=delhi.id, is_primary=True))
        asset = InfrastructureAsset(asset_code="DJB-ASSET-001", name="Dwarka distribution main", asset_type="pipeline", address="Dwarka Sector 21", jurisdiction="Delhi", jurisdiction_id=delhi.id)
        db.add_all([worker, asset]); db.commit(); worker_id = str(worker.id); asset_id = str(asset.id)
    finally:
        db.close()
    admin_headers = login(client, "root@example.in")
    assigned = client.post(f"/api/v1/complaints/{complaint['id']}/assignments", headers=admin_headers, json={"field_worker_id": worker_id})
    assert assigned.status_code == 201, assigned.text
    worker_headers = login(client, "worker@example.in")
    notifications = client.get("/api/v1/notifications", headers=worker_headers)
    assert notifications.status_code == 200 and len(notifications.json()) == 1
    assert client.patch(f"/api/v1/notifications/{notifications.json()[0]['id']}/read", headers=worker_headers).status_code == 204
    maintenance = client.post("/api/v1/maintenance-records", headers=worker_headers, json={"asset_id":asset_id,"complaint_id":complaint["id"],"summary":"Repaired leaking pipe joint","details":"Installed a replacement seal and verified flow."})
    assert maintenance.status_code == 201, maintenance.text
    assert client.get("/api/v1/maintenance-records", headers=worker_headers).json()[0]["asset_id"] == asset_id
    started = client.patch(f"/api/v1/complaints/{complaint['id']}/status", headers=worker_headers, json={"status": "in_progress"})
    assert started.status_code == 200, started.text
    resolved = client.patch(f"/api/v1/complaints/{complaint['id']}/status", headers=worker_headers, json={"status": "resolved", "notes": "Repaired the damaged joint and confirmed normal flow."})
    assert resolved.status_code == 200, resolved.text
    image = client.post(f"/api/v1/complaints/{complaint['id']}/images", headers=citizen_headers, files={"file": ("test.png", png_fixture_bytes(), "image/png")})
    assert image.status_code == 409  # Closed complaints cannot receive new attachments.


def test_admin_can_create_and_list_scoped_field_workers(client):
    register(client)
    db = next(client.app.dependency_overrides[get_db]())
    try:
        jurisdiction = db.query(Jurisdiction).filter(Jurisdiction.name == "Delhi").one()
        department = Department(code="test-djb", name="Test Delhi Water Board")
        db.add(department); db.flush()
        db.add(DepartmentJurisdiction(department_id=department.id, jurisdiction_id=jurisdiction.id))
        admin = User(full_name="Zone Administrator", email="zone-admin@example.in", password_hash=hash_password("secure-password-123"), role=UserRole.DEPARTMENT_ADMIN, jurisdiction="Delhi", department_id=department.id)
        db.add(admin); db.flush()
        db.add(UserJurisdiction(user_id=admin.id, jurisdiction_id=jurisdiction.id, is_primary=True))
        db.commit()
    finally:
        db.close()
    headers = login(client, "zone-admin@example.in")
    worker = client.post("/api/v1/admin/field-workers", headers=headers, json={"full_name":"Rajesh Kumar","email":"rajesh@example.in","password":"secure-password-123","employee_code":"DJB-0042","zone":"Dwarka"})
    assert worker.status_code == 201, worker.text
    assert worker.json()["role"] == "field_worker"
    assert worker.json()["zone"] == "Dwarka"
    listed = client.get("/api/v1/admin/field-workers?zone=Dwarka", headers=headers)
    assert listed.status_code == 200
    assert listed.json()[0]["employee_code"] == "DJB-0042"
    quality = client.post("/api/v1/water-quality", headers=headers, json={"jurisdiction":"Delhi","location":"Dwarka Sector 21","ph":7.2,"turbidity_ntu":1.4,"source":"field_sample"})
    assert quality.status_code == 201, quality.text
    summary = client.get("/api/v1/admin/analytics/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["quality_records"] == 1
