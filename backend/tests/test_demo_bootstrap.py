from sqlalchemy import func, select

from app.core.config import settings
from app.db import get_db
from app.models.entities import (
    Complaint,
    Department,
    FieldWorker,
    InfrastructureAsset,
    Jurisdiction,
    MaintenanceRecord,
    User,
    UserRole,
    WaterQualityRecord,
)
from app.demo_bootstrap import DemoAccountInput, provision_demo_environment
from conftest import login, png_fixture_bytes


ACCOUNTS = {
    "super_admin": DemoAccountInput("demo.superadmin@example.in", "A-super-admin-demo-123!"),
    "department_admin": DemoAccountInput("demo.admin@example.in", "A-department-admin-123!"),
    "field_worker": DemoAccountInput("demo.worker@example.in", "A-field-worker-demo-123!"),
    "citizen": DemoAccountInput("demo.citizen@example.in", "A-citizen-account-123!"),
}


def test_demo_bootstrap_is_additive_idempotent_and_supports_real_workflows(client, monkeypatch):
    monkeypatch.setattr(settings, "default_jurisdiction", "demo-ward")
    db_factory = client.app.dependency_overrides[get_db]
    db = next(db_factory())
    try:
        first = provision_demo_environment(db, ACCOUNTS)
        db.commit()
        counts_after_first = (
            db.scalar(select(func.count()).select_from(User)),
            db.scalar(select(func.count()).select_from(InfrastructureAsset)),
            db.scalar(select(func.count()).select_from(Complaint)),
            db.scalar(select(func.count()).select_from(WaterQualityRecord)),
            db.scalar(select(func.count()).select_from(MaintenanceRecord)),
        )
        second = provision_demo_environment(db, ACCOUNTS)
        db.commit()
        counts_after_second = (
            db.scalar(select(func.count()).select_from(User)),
            db.scalar(select(func.count()).select_from(InfrastructureAsset)),
            db.scalar(select(func.count()).select_from(Complaint)),
            db.scalar(select(func.count()).select_from(WaterQualityRecord)),
            db.scalar(select(func.count()).select_from(MaintenanceRecord)),
        )
        assert first["jurisdiction_id"] == second["jurisdiction_id"]
        assert counts_after_first == counts_after_second
        ward = db.get(Jurisdiction, first["jurisdiction_id"])
        assert ward.code == "demo-ward" and ward.name == "DEMO Ward" and ward.level == "ward"
        assert db.scalar(select(func.count()).select_from(Department).where(Department.code == "demo-water-board")) == 1
        worker = db.scalar(select(FieldWorker).where(FieldWorker.id == first["field_worker_id"]))
        assert worker.user.role == UserRole.FIELD_WORKER
        assert all(asset.is_synthetic for asset in db.scalars(select(InfrastructureAsset)).all())
        assert all(item.is_synthetic for item in db.scalars(select(Complaint)).all())
        quality = db.scalars(select(WaterQualityRecord)).all()
        assert len(quality) == 2 and all(row.source == "synthetic_demo" for row in quality)
        assert all("not sensor readings" in row.notes for row in quality)
    finally:
        db.close()

    # Public signup now resolves only to the explicit DEMO Ward.
    registered = client.post("/api/v1/auth/register", json={
        "full_name": "New Demo Citizen", "email": "new-demo-citizen@example.in",
        "password": "new-citizen-demo-password-1!",
    })
    assert registered.status_code == 201, registered.text
    assert registered.json()["jurisdiction"] == "DEMO Ward"
    citizen_headers = login(client, registered.json()["email"], "new-citizen-demo-password-1!")
    admin_headers = login(client, ACCOUNTS["department_admin"].email, ACCOUNTS["department_admin"].password)
    worker_headers = login(client, ACCOUNTS["field_worker"].email, ACCOUNTS["field_worker"].password)
    super_headers = login(client, ACCOUNTS["super_admin"].email, ACCOUNTS["super_admin"].password)

    assert client.get("/api/v1/admin/analytics/summary", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/admin/analytics/summary", headers=citizen_headers).status_code == 403
    assert client.get("/api/v1/admin/analytics/summary", headers=super_headers).status_code == 200

    quality = client.get("/api/v1/water-quality", headers=admin_headers)
    assert quality.status_code == 200 and len(quality.json()) == 2
    assert all(row["source"] == "synthetic_demo" for row in quality.json())
    features = client.get(
        "/api/v1/gis/features?west=77.1&south=28.5&east=77.3&north=28.7&layers=incidents&layers=assets&layers=maintenance",
        headers=admin_headers,
    )
    assert features.status_code == 200
    assert features.json()["statistics"]["synthetic_features"] >= 7

    complaint = client.post("/api/v1/complaints", headers=citizen_headers, json={
        "title": "Demo citizen pipe report",
        "description": "A demo citizen reports visible water leakage beside a pipe joint.",
        "category": "leakage", "priority": "medium", "address": "DEMO Ward, Delhi",
        "latitude": 28.614, "longitude": 77.209,
    })
    assert complaint.status_code == 201, complaint.text
    image = client.post(
        f"/api/v1/complaints/{complaint.json()['id']}/images",
        headers=citizen_headers,
        files={"file": ("demo-input.png", png_fixture_bytes(), "image/png")},
    )
    assert image.status_code == 201, image.text
    inspection = client.post(
        f"/api/v1/vision/complaints/{complaint.json()['id']}/images/{image.json()['id']}/inspections",
        headers=citizen_headers,
    )
    assert inspection.status_code == 201, inspection.text
    assert inspection.json()["model_type"] == "demo"
    assert inspection.json()["predicted_category"] is None
    assert inspection.json()["confidence"] is None

    workers = client.get("/api/v1/admin/field-workers", headers=admin_headers)
    demo_worker = next(row for row in workers.json() if row["email"] == ACCOUNTS["field_worker"].email)
    assigned = client.post(
        f"/api/v1/complaints/{complaint.json()['id']}/assignments",
        headers=admin_headers,
        json={"field_worker_id": demo_worker["field_worker_id"]},
    )
    assert assigned.status_code == 201, assigned.text
    worker_complaints = client.get("/api/v1/complaints", headers=worker_headers)
    assert complaint.json()["id"] in {row["id"] for row in worker_complaints.json()}
