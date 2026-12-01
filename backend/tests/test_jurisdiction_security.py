from app.core.security import hash_password
from app.db import get_db
from app.models.entities import Department, DepartmentJurisdiction, FieldWorker, Jurisdiction, User, UserJurisdiction, UserRole
from conftest import login, png_fixture_bytes


def _identity(client, email: str, role: UserRole, area: str | None = "Delhi"):
    db = next(client.app.dependency_overrides[get_db]())
    try:
        jurisdiction = None
        if area:
            jurisdiction = db.query(Jurisdiction).filter(Jurisdiction.name == area).first()
            if jurisdiction is None:
                jurisdiction = Jurisdiction(code=f"legacy-{area.lower().replace(' ', '-')}", name=area, level="legacy")
                db.add(jurisdiction)
                db.flush()
        user = User(full_name=email.split("@")[0], email=email, password_hash=hash_password("secure-password-123"), role=role, jurisdiction=jurisdiction.name if jurisdiction else None, is_verified=True)
        db.add(user)
        db.flush()
        if jurisdiction:
            db.add(UserJurisdiction(user_id=user.id, jurisdiction_id=jurisdiction.id, is_primary=True))
        if role == UserRole.DEPARTMENT_ADMIN and jurisdiction:
            suffix = email.split('@')[0]
            department = Department(code=f"dept-{suffix}", name=f"Test department {suffix}")
            db.add(department)
            db.flush()
            db.add(DepartmentJurisdiction(department_id=department.id, jurisdiction_id=jurisdiction.id))
            user.department_id = department.id
        if role == UserRole.FIELD_WORKER:
            db.add(FieldWorker(user_id=user.id, employee_code=f"FW-{email.split('@')[0]}", zone=area or "System"))
        db.commit()
    finally:
        db.close()
    return login(client, email)


def _complaint(client, headers, title="Water leak report"):
    response = client.post("/api/v1/complaints", headers=headers, json={
        "title": title,
        "description": "Water is flowing from a damaged public water pipe near the community park.",
        "category": "leakage",
        "priority": "medium",
        "address": "Community park entrance, test area",
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_citizen_can_access_own_complaint(client):
    citizen = _identity(client, "owner@example.in", UserRole.CITIZEN)
    complaint = _complaint(client, citizen)
    assert client.get(f"/api/v1/complaints/{complaint['id']}", headers=citizen).status_code == 200
    assert [item["id"] for item in client.get("/api/v1/complaints", headers=citizen).json()] == [complaint["id"]]


def test_citizen_cannot_access_another_citizens_complaint(client):
    owner = _identity(client, "owner@example.in", UserRole.CITIZEN)
    other = _identity(client, "other@example.in", UserRole.CITIZEN)
    complaint = _complaint(client, owner)
    assert client.get(f"/api/v1/complaints/{complaint['id']}", headers=other).status_code == 403
    assert client.get("/api/v1/complaints", headers=other).json() == []


def test_field_worker_can_access_assigned_complaint(client):
    owner = _identity(client, "owner@example.in", UserRole.CITIZEN)
    worker = _identity(client, "worker@example.in", UserRole.FIELD_WORKER)
    super_admin = _identity(client, "root@example.in", UserRole.SUPER_ADMIN, None)
    complaint = _complaint(client, owner)
    db = next(client.app.dependency_overrides[get_db]())
    try:
        field_worker = db.query(FieldWorker).join(User).filter(User.email == "worker@example.in").one()
        worker_id = str(field_worker.id)
    finally:
        db.close()
    assigned = client.post(f"/api/v1/complaints/{complaint['id']}/assignments", headers=super_admin, json={"field_worker_id": worker_id})
    assert assigned.status_code == 201, assigned.text
    assert client.get(f"/api/v1/complaints/{complaint['id']}", headers=worker).status_code == 200
    db = next(client.app.dependency_overrides[get_db]())
    try:
        worker_user = db.query(User).filter(User.email == "worker@example.in").one()
        mumbai = Jurisdiction(code="legacy-mumbai", name="Mumbai", level="legacy")
        db.add(mumbai); db.commit()
        mumbai_id = str(mumbai.id)
        worker_user_id = str(worker_user.id)
    finally:
        db.close()
    blocked = client.put(f"/api/v1/admin/users/{worker_user_id}/jurisdictions", headers=super_admin, json={"jurisdiction_ids": [mumbai_id], "primary_jurisdiction_id": mumbai_id})
    assert blocked.status_code == 409


def test_field_worker_cannot_access_unassigned_complaint(client):
    owner = _identity(client, "owner@example.in", UserRole.CITIZEN)
    worker = _identity(client, "worker@example.in", UserRole.FIELD_WORKER)
    complaint = _complaint(client, owner)
    assert client.get(f"/api/v1/complaints/{complaint['id']}", headers=worker).status_code == 403
    assert client.patch(f"/api/v1/complaints/{complaint['id']}/status", headers=worker, json={"status": "in_progress"}).status_code == 403


def test_department_admin_can_access_its_jurisdiction(client):
    owner = _identity(client, "owner@example.in", UserRole.CITIZEN, "Delhi")
    admin = _identity(client, "admin@example.in", UserRole.DEPARTMENT_ADMIN, "Delhi")
    complaint = _complaint(client, owner)
    assert client.get(f"/api/v1/complaints/{complaint['id']}", headers=admin).status_code == 200
    assert client.get("/api/v1/complaints", headers=admin).json()[0]["id"] == complaint["id"]


def test_department_admin_cannot_access_another_jurisdiction(client):
    owner = _identity(client, "mumbai-owner@example.in", UserRole.CITIZEN, "Mumbai")
    admin = _identity(client, "admin@example.in", UserRole.DEPARTMENT_ADMIN, "Delhi")
    complaint = _complaint(client, owner)
    assert client.get(f"/api/v1/complaints/{complaint['id']}", headers=admin).status_code == 403


def test_department_admin_scope_is_bounded_by_department_mandate(client):
    owner = _identity(client, "mumbai-owner@example.in", UserRole.CITIZEN, "Mumbai")
    admin = _identity(client, "admin@example.in", UserRole.DEPARTMENT_ADMIN, "Delhi")
    complaint = _complaint(client, owner)
    db = next(client.app.dependency_overrides[get_db]())
    try:
        admin_user = db.query(User).filter(User.email == "admin@example.in").one()
        mumbai = db.query(Jurisdiction).filter(Jurisdiction.name == "Mumbai").one()
        db.add(UserJurisdiction(user_id=admin_user.id, jurisdiction_id=mumbai.id, is_primary=False))
        db.commit()
    finally:
        db.close()
    assert client.get(f"/api/v1/complaints/{complaint['id']}", headers=admin).status_code == 403


def test_citizen_registration_fails_closed_for_ambiguous_default_jurisdiction(client):
    db = next(client.app.dependency_overrides[get_db]())
    try:
        db.add(Jurisdiction(code="another-delhi", name="Delhi", level="legacy"))
        db.commit()
    finally:
        db.close()
    response = client.post("/api/v1/auth/register", json={
        "full_name": "Ambiguous Signup", "email": "ambiguous@example.in",
        "phone": "+919876543210", "password": "secure-password-123",
    })
    assert response.status_code == 503


def test_department_parent_membership_covers_child_jurisdiction(client):
    owner_token = _identity(client, "ward-owner@example.in", UserRole.CITIZEN, "Central Ward")
    admin_token = _identity(client, "district-admin@example.in", UserRole.DEPARTMENT_ADMIN, "Metro District")
    db = next(client.app.dependency_overrides[get_db]())
    try:
        district = db.query(Jurisdiction).filter(Jurisdiction.name == "Metro District").one()
        ward = Jurisdiction(code="metro-central-ward", name="Central Ward", level="ward", parent_id=district.id)
        db.add(ward)
        db.flush()
        owner = db.query(User).filter(User.email == "ward-owner@example.in").one()
        owner_membership = db.query(UserJurisdiction).filter(UserJurisdiction.user_id == owner.id).one()
        owner_membership.jurisdiction_id = ward.id
        admin = db.query(User).filter(User.email == "district-admin@example.in").one()
        admin_membership = db.query(UserJurisdiction).filter(UserJurisdiction.user_id == admin.id).one()
        admin_membership.jurisdiction_id = district.id
        department_link = db.query(DepartmentJurisdiction).filter(DepartmentJurisdiction.department_id == admin.department_id).one()
        department_link.jurisdiction_id = district.id
        db.commit()
    finally:
        db.close()
    complaint = _complaint(client, owner_token)
    assert client.get(f"/api/v1/complaints/{complaint['id']}", headers=admin_token).status_code == 200


def test_super_admin_can_access_system_wide_information(client):
    delhi = _identity(client, "delhi-owner@example.in", UserRole.CITIZEN, "Delhi")
    mumbai = _identity(client, "mumbai-owner@example.in", UserRole.CITIZEN, "Mumbai")
    root = _identity(client, "root@example.in", UserRole.SUPER_ADMIN, None)
    first = _complaint(client, delhi, "Delhi leak report")
    second = _complaint(client, mumbai, "Mumbai leak report")
    assert client.get(f"/api/v1/complaints/{first['id']}", headers=root).status_code == 200
    assert client.get(f"/api/v1/complaints/{second['id']}", headers=root).status_code == 200
    summary = client.get("/api/v1/admin/analytics/summary", headers=root)
    assert summary.status_code == 200
    assert summary.json()["total_complaints"] == 2


def test_direct_api_requests_require_authorization(client):
    citizen = _identity(client, "owner@example.in", UserRole.CITIZEN)
    complaint = _complaint(client, citizen)
    assert client.get(f"/api/v1/complaints/{complaint['id']}").status_code == 401
    assert client.get("/api/v1/admin/analytics/summary", headers=citizen).status_code == 403
    assert client.get("/api/v1/admin/assets", headers=citizen).status_code == 403


def test_uploaded_image_access_obeys_parent_complaint_permissions(client):
    owner = _identity(client, "owner@example.in", UserRole.CITIZEN)
    other = _identity(client, "other@example.in", UserRole.CITIZEN)
    complaint = _complaint(client, owner)
    image = client.post(f"/api/v1/complaints/{complaint['id']}/images", headers=owner, files={"file": ("leak.png", png_fixture_bytes(), "image/png")})
    assert image.status_code == 201, image.text
    image_id = image.json()["id"]
    assert client.get(f"/api/v1/complaints/{complaint['id']}/images", headers=other).status_code == 403
    assert client.get(f"/api/v1/complaints/{complaint['id']}/images/{image_id}/file", headers=other).status_code == 403


def test_department_analytics_are_isolated_and_super_admin_is_global(client):
    delhi_owner = _identity(client, "delhi-owner@example.in", UserRole.CITIZEN, "Delhi")
    mumbai_owner = _identity(client, "mumbai-owner@example.in", UserRole.CITIZEN, "Mumbai")
    delhi_admin = _identity(client, "delhi-admin@example.in", UserRole.DEPARTMENT_ADMIN, "Delhi")
    _complaint(client, delhi_owner, "Delhi leak report")
    _complaint(client, mumbai_owner, "Mumbai leak report")
    summary = client.get("/api/v1/admin/analytics/summary", headers=delhi_admin)
    assert summary.status_code == 200
    assert summary.json()["total_complaints"] == 1
    assert client.get("/api/v1/admin/analytics/summary?jurisdiction=Mumbai", headers=delhi_admin).status_code == 403
    root = _identity(client, "root@example.in", UserRole.SUPER_ADMIN, None)
    system = client.get("/api/v1/admin/analytics/summary", headers=root)
    assert system.status_code == 200 and system.json()["total_complaints"] == 2
