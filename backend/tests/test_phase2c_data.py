from datetime import datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.security import hash_password
from app.models.entities import (
    Complaint, ComplaintStatus, Department, DepartmentJurisdiction,
    Jurisdiction, Priority, User, UserJurisdiction, UserRole, WaterQualityRecord,
)
from conftest import login, register


def _provision_admin(client, email, jurisdiction_name="Delhi"):
    db = next(client.app.dependency_overrides[__import__("app.db", fromlist=["get_db"]).get_db]())
    try:
        jurisdiction = db.scalar(select(Jurisdiction).where(Jurisdiction.name == jurisdiction_name))
        department = Department(code=f"dept-{email.split('@')[0]}", name=f"Department {email}")
        db.add(department)
        db.flush()
        db.add(DepartmentJurisdiction(department_id=department.id, jurisdiction_id=jurisdiction.id))
        admin = User(full_name="Scoped Admin", email=email, password_hash=hash_password("secure-password-123"), role=UserRole.DEPARTMENT_ADMIN, department_id=department.id, jurisdiction=jurisdiction.name)
        db.add(admin)
        db.flush()
        db.add(UserJurisdiction(user_id=admin.id, jurisdiction_id=jurisdiction.id, is_primary=True))
        db.commit()
    finally:
        db.close()
    return login(client, email)


def test_admin_dashboard_aggregates_database_and_resolution_average_excludes_open(client):
    register(client)
    headers = _provision_admin(client, "analytics-admin@example.in")
    db = next(client.app.dependency_overrides[__import__("app.db", fromlist=["get_db"]).get_db]())
    try:
        user = db.scalar(select(User).where(User.email == "citizen@example.in"))
        jurisdiction = db.scalar(select(Jurisdiction).where(Jurisdiction.name == "Delhi"))
        now = datetime.now(timezone.utc)
        db.add_all([
            Complaint(public_id="JR-TST-RESOLVED", reporter_id=user.id, title="Resolved leak report", description="A repaired leak at the community supply line.", category="leakage", priority=Priority.CRITICAL, status=ComplaintStatus.RESOLVED, address="Delhi", jurisdiction="Delhi", jurisdiction_id=jurisdiction.id, created_at=now-timedelta(hours=4), updated_at=now, resolved_at=now),
            Complaint(public_id="JR-TST-OPEN", reporter_id=user.id, title="Open tap report", description="A broken public water tap needs inspection.", category="broken_public_tap", priority=Priority.HIGH, status=ComplaintStatus.SUBMITTED, address="Delhi", jurisdiction="Delhi", jurisdiction_id=jurisdiction.id, created_at=now, updated_at=now),
        ])
        db.commit()
    finally:
        db.close()
    response = client.get("/api/v1/admin/analytics/summary", headers=headers)
    assert response.status_code == 200, response.text
    metrics = response.json()
    assert metrics["total_complaints"] == 2
    assert metrics["resolved_complaints"] == 1
    assert metrics["critical_complaints"] == 0  # critical resolved reports are excluded
    assert metrics["high_priority_complaints"] == 1
    assert metrics["average_resolution_hours"] == 4.0
    assert sum(month["received"] for month in metrics["monthly_trends"]) == 2
    assert {item["name"]: item["count"] for item in metrics["category_distribution"]} == {"leakage": 1, "broken_public_tap": 1}
    assert client.get("/api/v1/admin/analytics/summary", headers=login(client)).status_code == 403


def test_dashboard_scope_and_out_of_scope_filter_are_enforced(client):
    register(client)
    second = client.post("/api/v1/admin/jurisdictions", headers=login(client), json={"code":"other-state","name":"Other State","level":"state"})
    # Citizens cannot create jurisdiction records.
    assert second.status_code == 403
    admin_headers = _provision_admin(client, "scope-admin@example.in")
    assert client.get("/api/v1/admin/analytics/summary?jurisdiction=Delhi", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/admin/analytics/summary?jurisdiction_id=00000000-0000-0000-0000-000000000001", headers=admin_headers).status_code == 403
    db = next(client.app.dependency_overrides[__import__("app.db", fromlist=["get_db"]).get_db]())
    try:
        worker = User(full_name="Field Worker", email="phase2c-worker@example.in", password_hash=hash_password("secure-password-123"), role=UserRole.FIELD_WORKER)
        db.add(worker)
        db.commit()
    finally:
        db.close()
    assert client.get("/api/v1/admin/analytics/summary", headers=login(client, "phase2c-worker@example.in")).status_code == 403


def test_quality_history_is_database_backed_and_role_scoped(client):
    register(client)
    admin_headers = _provision_admin(client, "quality-admin@example.in")
    created = client.post("/api/v1/water-quality", headers=admin_headers, json={"jurisdiction":"Delhi","location":"Dwarka Sector 21","ph":7.1,"turbidity_ntu":None,"chlorine_mg_l":0.3,"tds_mg_l":210,"source":"manual"})
    assert created.status_code == 201, created.text
    history = client.get("/api/v1/water-quality?limit=100", headers=admin_headers)
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["ph"] == 7.1
    assert history.json()[0]["turbidity_ntu"] is None
    assert history.json()[0]["source"] == "manual"
    assert client.get("/api/v1/water-quality", headers=login(client)).status_code == 403


def test_gis_feature_does_not_expose_complaint_narrative(client):
    register(client)
    citizen_headers = login(client)
    created = client.post("/api/v1/complaints", headers=citizen_headers, json={"title":"Located pipeline leak","description":"Private narrative includes a citizen phone number 9999999999.","category":"leakage","address":"Dwarka Sector 21","latitude":28.55,"longitude":77.05})
    assert created.status_code == 201, created.text
    result = client.get("/api/v1/gis/features?layers=incidents", headers=citizen_headers)
    assert result.status_code == 200
    feature = result.json()["features"][0]
    assert feature["public_id"] == created.json()["public_id"]
    assert feature["detail"] is None
    assert "9999999999" not in str(feature)


def test_gis_bounds_and_result_caps_are_validated_and_truncation_reported(client):
    register(client)
    headers = login(client)
    db_factory = client.app.dependency_overrides[__import__("app.db", fromlist=["get_db"]).get_db]
    db = next(db_factory())
    try:
        reporter = db.scalar(select(User).where(User.email == "citizen@example.in"))
        jurisdiction = db.scalar(select(Jurisdiction).where(Jurisdiction.name == "Delhi"))
        db.add_all([
            Complaint(id=uuid4(), public_id=f"JR-LIMIT-{index}", reporter_id=reporter.id, title=f"Located leak {index}", description="Leak reported for GIS retrieval testing.", category="leakage", priority=Priority.MEDIUM, status=ComplaintStatus.SUBMITTED, address="Dwarka", latitude=28.5 + index * .01, longitude=77.0 + index * .01, jurisdiction="Delhi", jurisdiction_id=jurisdiction.id)
            for index in range(3)
        ])
        db.commit()
    finally:
        db.close()

    response = client.get("/api/v1/gis/features?layers=incidents&west=76&south=27&east=78&north=30&limit=2", headers=headers)
    assert response.status_code == 200, response.text
    assert len(response.json()["features"]) == 2
    assert response.json()["truncated"] is True
    assert client.get("/api/v1/gis/features?layers=incidents&west=-180&south=-90&east=180&north=90", headers=headers).status_code == 422
    assert client.get("/api/v1/gis/features?layers=incidents&limit=501", headers=headers).status_code == 422
    assert client.get("/api/v1/gis/features?layers=incidents&status=not-a-status", headers=headers).status_code == 422


def test_gis_features_remain_department_jurisdiction_scoped(client):
    register(client)
    headers = _provision_admin(client, "gis-scope-admin@example.in")
    db_factory = client.app.dependency_overrides[__import__("app.db", fromlist=["get_db"]).get_db]
    db = next(db_factory())
    try:
        other_jurisdiction = Jurisdiction(code="gis-other-scope", name="Other GIS Scope", level="state")
        db.add(other_jurisdiction)
        reporter = User(full_name="Other Area Reporter", email="gis-other-reporter@example.in", password_hash=hash_password("secure-password-123"), role=UserRole.CITIZEN, jurisdiction=other_jurisdiction.name)
        db.add(reporter)
        db.flush()
        db.add(UserJurisdiction(user_id=reporter.id, jurisdiction_id=other_jurisdiction.id, is_primary=True))
        other_complaint = Complaint(public_id="JR-GIS-OTHER-SCOPE", reporter_id=reporter.id, title="Other area leak", description="Located leak in a different authorized service area.", category="leakage", priority=Priority.MEDIUM, status=ComplaintStatus.SUBMITTED, address="Other area", latitude=28.56, longitude=77.06, jurisdiction=other_jurisdiction.name, jurisdiction_id=other_jurisdiction.id)
        db.add(other_complaint)
        db.commit()
        other_id = str(other_complaint.id)
    finally:
        db.close()

    response = client.get("/api/v1/gis/features?layers=incidents&west=77&south=28&east=78&north=29", headers=headers)
    assert response.status_code == 200, response.text
    ids = {feature["id"] for feature in response.json()["features"]}
    assert other_id not in ids


def test_analytics_month_buckets_use_ist_boundaries_and_zero_fill(client, monkeypatch):
    from app.api.v1 import admin as admin_api

    register(client)
    headers = _provision_admin(client, "month-admin@example.in")
    ist = ZoneInfo("Asia/Kolkata")
    frozen_now = datetime(2026, 8, 15, 12, tzinfo=ist)

    class FrozenDateTime:
        @classmethod
        def now(cls, tz=None):
            return frozen_now.astimezone(tz) if tz else frozen_now.replace(tzinfo=None)

    monkeypatch.setattr(admin_api, "datetime", FrozenDateTime)
    db_factory = client.app.dependency_overrides[__import__("app.db", fromlist=["get_db"]).get_db]
    db = next(db_factory())
    try:
        reporter = db.scalar(select(User).where(User.email == "citizen@example.in"))
        jurisdiction = db.scalar(select(Jurisdiction).where(Jurisdiction.name == "Delhi"))
        before_ist_month = datetime(2026, 7, 31, 18, 29, tzinfo=timezone.utc)
        after_ist_month = datetime(2026, 7, 31, 18, 30, tzinfo=timezone.utc)
        records = [
            ("JR-IST-JUL", before_ist_month, before_ist_month),
            ("JR-IST-AUG", after_ist_month, after_ist_month),
            ("JR-IST-RESOLVE", before_ist_month, after_ist_month),
        ]
        db.add_all([
            Complaint(public_id=public_id, reporter_id=reporter.id, title="Month-boundary complaint", description="Complaint created to verify reporting month boundaries.", category="leakage", priority=Priority.MEDIUM, status=ComplaintStatus.RESOLVED, address="Delhi", jurisdiction="Delhi", jurisdiction_id=jurisdiction.id, created_at=created_at, updated_at=resolved_at, resolved_at=resolved_at)
            for public_id, created_at, resolved_at in records
        ])
        db.commit()
    finally:
        db.close()

    response = client.get("/api/v1/admin/analytics/summary", headers=headers)
    assert response.status_code == 200, response.text
    trends = {row["month"]: row for row in response.json()["monthly_trends"]}
    assert list(trends) == ["2026-03", "2026-04", "2026-05", "2026-06", "2026-07", "2026-08"]
    assert trends["2026-03"]["received"] == 0 and trends["2026-03"]["resolved"] == 0
    assert trends["2026-07"]["received"] == 2 and trends["2026-07"]["resolved"] == 1
    assert trends["2026-08"]["received"] == 1 and trends["2026-08"]["resolved"] == 2
