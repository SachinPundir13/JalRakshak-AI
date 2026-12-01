from uuid import uuid4

from app.db import get_db
from app.models.entities import AuditLog, Department, DepartmentJurisdiction, Jurisdiction, User, UserJurisdiction
from app.models.entities import UserRole
from conftest import login
from test_jurisdiction_security import _identity


def _tenant(client, email: str, area: str):
    headers = _identity(client, email, UserRole.DEPARTMENT_ADMIN, area)
    db = next(client.app.dependency_overrides[get_db]())
    try:
        user = db.query(User).filter(User.email == email).one()
        jurisdiction_id = db.query(UserJurisdiction.jurisdiction_id).filter(UserJurisdiction.user_id == user.id).scalar()
        return headers, user.department_id, jurisdiction_id
    finally:
        db.close()


def _create(client, headers, department_id, jurisdiction_id, name="Pipeline reference set"):
    return client.post("/api/v1/datasets", headers=headers, json={
        "name": name,
        "description": "Department-approved infrastructure inspection images",
        "department_id": str(department_id),
        "jurisdiction_id": str(jurisdiction_id),
    })


def test_department_admin_can_create_list_read_and_archive_scoped_collection(client):
    admin, department_id, jurisdiction_id = _tenant(client, "dataset-admin@example.in", "Delhi")
    created = _create(client, admin, department_id, jurisdiction_id)
    assert created.status_code == 201, created.text
    collection = created.json()
    assert collection["created_by_id"]
    assert collection["status"] == "active"
    assert collection["department_id"] == str(department_id)
    assert [row["id"] for row in client.get("/api/v1/datasets", headers=admin).json()] == [collection["id"]]
    assert client.get(f"/api/v1/datasets/{collection['id']}", headers=admin).status_code == 200
    archived = client.patch(f"/api/v1/datasets/{collection['id']}", headers=admin, json={"status": "archived"})
    assert archived.status_code == 200 and archived.json()["status"] == "archived"
    db = next(client.app.dependency_overrides[get_db]())
    try:
        event = db.query(AuditLog).filter(AuditLog.entity_id == collection["id"], AuditLog.action == "dataset_collection.created").one()
        update_event = db.query(AuditLog).filter(AuditLog.entity_id == collection["id"], AuditLog.action == "dataset_collection.updated").one()
        assert event.action == "dataset_collection.created"
        assert event.details["jurisdiction_id"] == str(jurisdiction_id)
        assert update_event.details["updated_fields"] == ["status"]
    finally:
        db.close()


def test_department_admin_cannot_forge_department_or_jurisdiction(client):
    admin, department_id, jurisdiction_id = _tenant(client, "dataset-owner@example.in", "Delhi")
    other_admin, other_department_id, other_jurisdiction_id = _tenant(client, "dataset-other@example.in", "Mumbai")
    assert _create(client, admin, other_department_id, other_jurisdiction_id).status_code == 403
    assert _create(client, admin, department_id, other_jurisdiction_id).status_code == 403
    owned = _create(client, admin, department_id, jurisdiction_id).json()
    assert client.get(f"/api/v1/datasets/{owned['id']}", headers=other_admin).status_code == 404
    assert client.get("/api/v1/datasets", headers=other_admin).json() == []


def test_department_admin_can_scope_to_authorized_descendant_jurisdiction(client):
    admin, department_id, jurisdiction_id = _tenant(client, "dataset-parent-admin@example.in", "Delhi")
    db = next(client.app.dependency_overrides[get_db]())
    try:
        child = Jurisdiction(code=f"ward-{uuid4().hex[:8]}", name="Ward Child", level="legacy", parent_id=jurisdiction_id)
        db.add(child)
        db.commit()
        child_id = child.id
        db.add(DepartmentJurisdiction(department_id=department_id, jurisdiction_id=child_id))
        db.commit()
    finally:
        db.close()
    created = _create(client, admin, department_id, child_id, "Child ward collection")
    assert created.status_code == 201, created.text


def test_only_department_and_super_admin_roles_can_manage_collections(client):
    assert client.get("/api/v1/datasets").status_code == 401
    citizen = _identity(client, "dataset-citizen@example.in", UserRole.CITIZEN)
    worker = _identity(client, "dataset-worker@example.in", UserRole.FIELD_WORKER)
    root = _identity(client, "dataset-root@example.in", UserRole.SUPER_ADMIN, None)
    assert client.get("/api/v1/datasets", headers=citizen).status_code == 403
    assert client.get("/api/v1/datasets", headers=worker).status_code == 403
    admin, department_id, jurisdiction_id = _tenant(client, "dataset-super-target@example.in", "Delhi")
    created = _create(client, root, department_id, jurisdiction_id, "Supervised collection")
    assert created.status_code == 201, created.text
    assert client.get("/api/v1/datasets", headers=root).status_code == 200


def test_collection_ownership_is_not_mutable_and_duplicate_names_conflict(client):
    admin, department_id, jurisdiction_id = _tenant(client, "dataset-update-admin@example.in", "Delhi")
    created = _create(client, admin, department_id, jurisdiction_id).json()
    duplicate = _create(client, admin, department_id, jurisdiction_id)
    assert duplicate.status_code == 409
    response = client.patch(f"/api/v1/datasets/{created['id']}", headers=admin, json={
        "department_id": str(uuid4()), "jurisdiction_id": str(uuid4()), "name": "Renamed collection",
    })
    assert response.status_code == 200
    assert response.json()["department_id"] == str(department_id)
    assert response.json()["jurisdiction_id"] == str(jurisdiction_id)
