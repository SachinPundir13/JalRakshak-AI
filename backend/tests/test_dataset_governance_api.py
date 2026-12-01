import hashlib
import io
import json
import zipfile
from uuid import UUID

from app.core.security import hash_password
from app.core.config import settings
from app.db import get_db
from app.models.entities import DatasetExportLog, DatasetImage, DatasetRelease, Jurisdiction, User, UserJurisdiction, UserRole
from conftest import login
from test_dataset_collections_api import _create, _tenant
from test_dataset_imports_api import _department_name, _png, _upload, _zip_bundle
from test_jurisdiction_security import _identity


def _add_scoped_admin(client, email, department_id, jurisdiction_id):
    db = next(client.app.dependency_overrides[get_db]())
    try:
        jurisdiction = db.get(Jurisdiction, jurisdiction_id)
        user = User(full_name="Independent Reviewer", email=email, password_hash=hash_password("secure-password-123"),
            role=UserRole.DEPARTMENT_ADMIN, department_id=department_id, jurisdiction=jurisdiction.name,
            is_active=True, is_verified=True)
        db.add(user); db.flush()
        db.add(UserJurisdiction(user_id=user.id, jurisdiction_id=jurisdiction_id, is_primary=True))
        db.commit()
    finally:
        db.close()
    return login(client, email)


def _setup_collection(client, tmp_path, monkeypatch, suffix="main"):
    monkeypatch.setattr(settings, "dataset_storage_dir", str(tmp_path / "private"))
    email = f"governance-{suffix}@example.in"
    admin, department_id, jurisdiction_id = _tenant(client, email, "Delhi")
    collection = _create(client, admin, department_id, jurisdiction_id, f"Governance {suffix}").json()
    imported = _upload(client, admin, collection["id"], _zip_bundle(_department_name(client, email)))
    assert imported.status_code == 201, imported.text
    image = client.get(f"/api/v1/datasets/{collection['id']}/images", headers=admin).json()[0]
    return admin, department_id, jurisdiction_id, collection, image


def test_rights_annotation_adjudication_readiness_release_and_export(client, tmp_path, monkeypatch):
    admin, department_id, jurisdiction_id, collection, image = _setup_collection(client, tmp_path, monkeypatch)
    base = f"/api/v1/datasets/{collection['id']}"
    readiness = client.get(f"{base}/readiness", headers=admin).json()
    assert readiness["total_imported_images"] == readiness["valid_images"] == 1
    assert readiness["rights_pending"] == 1 and readiness["eligible_for_future_release"] == 0
    ineligible_release = client.post(f"{base}/releases", headers=admin, json={"version": "not-ready-v1"})
    assert ineligible_release.status_code == 409
    assert client.get(f"{base}/releases", headers=admin).json() == []

    rights = client.post(f"{base}/images/{image['id']}/rights", headers=admin, json={
        "action": "verify", "evidence_reference": "permit:department-2026-88",
        "reason": "Department permission and intended use checked against the referenced record.",
    })
    assert rights.status_code == 200, rights.text
    assert rights.json()["rights_status"] == "VERIFIED"
    assert rights.json()["rights_reviewer_id"]
    history = client.get(f"{base}/images/{image['id']}/rights-history", headers=admin).json()
    assert len(history) == 1 and history[0]["to_status"] == "VERIFIED" and history[0]["reviewed_at"]

    worker = _identity(client, "governance-worker@example.in", UserRole.FIELD_WORKER, "Delhi")
    db = next(client.app.dependency_overrides[get_db]())
    try:
        worker_user = db.query(User).filter(User.email == "governance-worker@example.in").one()
        worker_user.department_id = department_id
        db.commit()
    finally:
        db.close()
    task = client.post(f"{base}/annotation-tasks", headers=admin, json={
        "image_id": image["id"], "annotator_id": str(worker_user.id),
    })
    assert task.status_code == 201, task.text
    task_id = task.json()["id"]
    assert client.get("/api/v1/datasets/annotation-tasks/mine", headers=worker).json()[0]["id"] == task_id
    assert client.get(f"/api/v1/datasets/annotation-tasks/{task_id}/image", headers=worker).status_code == 200
    submitted = client.post(f"/api/v1/datasets/annotation-tasks/{task_id}/submission", headers=worker,
        json={"category_id": "PIPE_DAMAGE", "notes": "Visible crack and separation at the pipe joint."})
    assert submitted.status_code == 201, submitted.text
    annotation_id = submitted.json()["annotation"]["id"]
    assert client.post(f"{base}/annotations/{annotation_id}/review", headers=worker, json={
        "action": "verify", "reason": "Trying to review my own annotation.",
    }).status_code == 403

    disagreement = client.post(f"{base}/annotations/{annotation_id}/review", headers=admin, json={
        "action": "disagree", "category_id": "LEAKAGE", "reason": "Evidence appears to show active flow at the joint.",
    })
    assert disagreement.status_code == 200 and disagreement.json()["status"] == "ADJUDICATION_REQUIRED"
    second_admin = _add_scoped_admin(client, "governance-independent@example.in", department_id, jurisdiction_id)
    assert client.post(f"{base}/annotations/{annotation_id}/adjudicate", headers=admin, json={
        "category_id": "PIPE_DAMAGE", "reason": "Independent review supports the visible structural crack.",
    }).status_code == 403
    adjudicated = client.post(f"{base}/annotations/{annotation_id}/adjudicate", headers=second_admin, json={
        "category_id": "PIPE_DAMAGE", "reason": "Independent review supports the visible structural crack.",
    })
    assert adjudicated.status_code == 200 and adjudicated.json()["status"] == "COMPLETED"
    assert [item["action"] for item in adjudicated.json()["annotation"]["history"]] == ["SUBMITTED", "DISAGREEMENT", "ADJUDICATED"]

    # A later independent label that conflicts with a prior verified category must not
    # override an explicit adjudication for the image.
    followup_task = client.post(f"{base}/annotation-tasks", headers=admin, json={
        "image_id": image["id"], "annotator_id": task.json()["assigned_annotator_id"],
    })
    assert followup_task.status_code == 201
    followup_submission = client.post(f"/api/v1/datasets/annotation-tasks/{followup_task.json()['id']}/submission",
        headers=worker, json={"category_id": "LEAKAGE", "notes": "Visible water flow near the damaged joint."})
    assert followup_submission.status_code == 201
    followup_annotation_id = followup_submission.json()["annotation"]["id"]
    assert client.post(f"{base}/annotations/{followup_annotation_id}/review", headers=admin, json={
        "action": "verify", "reason": "Independent reviewer sees water flow for this later review.",
    }).status_code == 200

    readiness = client.get(f"{base}/readiness", headers=admin).json()
    assert readiness["rights_verified"] == 1
    assert readiness["annotated_images"] == 1 and readiness["verified_annotations"] == 2
    assert readiness["counts_by_category"] == {"PIPE_DAMAGE": 1}
    assert readiness["eligible_for_future_release"] == 1

    created = client.post(f"{base}/releases", headers=admin, json={"version": "department-v1"})
    assert created.status_code == 201, created.text
    release_id = created.json()["id"]
    detail = client.get(f"{base}/releases/{release_id}", headers=admin).json()
    assert detail["manifest_sha256"] == hashlib.sha256(json.dumps(detail["manifest"], sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    assert client.post(f"{base}/releases/{release_id}/decision", headers=admin, json={
        "action": "approve", "reason": "Approve my own release version.",
    }).status_code == 403
    approved = client.post(f"{base}/releases/{release_id}/decision", headers=second_admin, json={
        "action": "approve", "reason": "Manifest and eligibility reviewed independently.",
    })
    assert approved.status_code == 200 and approved.json()["status"] == "APPROVED"
    exported = client.post(f"{base}/releases/{release_id}/export", headers=second_admin)
    assert exported.status_code == 200 and exported.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        assert len([name for name in archive.namelist() if name.startswith("images/")]) == 1
        assert "manifest.json" in archive.namelist()
    db = next(client.app.dependency_overrides[get_db]())
    try:
        log = db.query(DatasetExportLog).filter(DatasetExportLog.release_id == UUID(release_id)).one()
        assert log.image_count == 1 and log.archive_sha256
    finally:
        db.close()

    revoked = client.post(f"{base}/images/{image['id']}/rights", headers=second_admin, json={
        "action": "revoke", "evidence_reference": "withdrawal:department-2026-9",
        "reason": "Department authorization was formally withdrawn.",
    })
    assert revoked.status_code == 200 and revoked.json()["rights_status"] == "REVOKED"
    assert client.post(f"{base}/releases/{release_id}/export", headers=admin).status_code == 409
    assert client.get(f"{base}/readiness", headers=admin).json()["eligible_for_future_release"] == 0


def test_department_scope_and_manifest_integrity_are_enforced(client, tmp_path, monkeypatch):
    admin, _, _, collection, image = _setup_collection(client, tmp_path, monkeypatch, "scope")
    other_admin, other_department, other_jurisdiction = _tenant(client, "governance-other@example.in", "Mumbai")
    other_collection = _create(client, other_admin, other_department, other_jurisdiction, "Other governance").json()
    foreign_base = f"/api/v1/datasets/{other_collection['id']}"
    assert client.get(f"{foreign_base}/readiness", headers=admin).status_code == 404
    assert client.get(f"{foreign_base}/images/{image['id']}/rights-history", headers=other_admin).status_code == 404

    base = f"/api/v1/datasets/{collection['id']}"
    client.post(f"{base}/images/{image['id']}/rights", headers=admin, json={
        "action": "verify", "evidence_reference": "permit:scope-test",
        "reason": "Verified source permission and license reference.",
    })
    worker = _identity(client, "governance-integrity-worker@example.in", UserRole.FIELD_WORKER, "Delhi")
    db = next(client.app.dependency_overrides[get_db]())
    try:
        worker_user = db.query(User).filter(User.email == "governance-integrity-worker@example.in").one()
        worker_user.department_id = UUID(collection["department_id"])
        db.commit()
    finally:
        db.close()
    task = client.post(f"{base}/annotation-tasks", headers=admin, json={"image_id": image["id"], "annotator_id": str(worker_user.id)}).json()
    submitted = client.post(f"/api/v1/datasets/annotation-tasks/{task['id']}/submission", headers=worker,
        json={"category_id": "TAP_DAMAGE", "notes": "Tap handle is visibly fractured."}).json()
    annotation_id = submitted["annotation"]["id"]
    client.post(f"{base}/annotations/{annotation_id}/review", headers=admin,
        json={"action": "verify", "reason": "Independent reviewer confirms visible evidence."})
    release = client.post(f"{base}/releases", headers=admin, json={"version": "integrity-v1"}).json()
    db = next(client.app.dependency_overrides[get_db]())
    try:
        row = db.get(DatasetRelease, UUID(release["id"]))
        row.manifest = {"tampered": True}
        db.commit()
    finally:
        db.close()
    second_admin = _add_scoped_admin(client, "governance-integrity-approver@example.in", UUID(collection["department_id"]), UUID(collection["jurisdiction_id"]))
    response = client.post(f"{base}/releases/{release['id']}/decision", headers=second_admin,
        json={"action": "approve", "reason": "Review tampered manifest."})
    assert response.status_code == 409 and "integrity" in response.json()["detail"].lower()


def test_rights_reject_and_expire_transitions_are_audited_and_terminal(client, tmp_path, monkeypatch):
    admin, _, _, collection, first_image = _setup_collection(client, tmp_path, monkeypatch, "transitions")
    email = "governance-transitions@example.in"
    second_zip = _zip_bundle(_department_name(client, email), image_bytes=_png((15, 180, 210)), image_path="images/second.png")
    imported = _upload(client, admin, collection["id"], second_zip)
    assert imported.status_code == 201
    images = client.get(f"/api/v1/datasets/{collection['id']}/images", headers=admin).json()
    second_image = next(image for image in images if image["id"] != first_image["id"])
    base = f"/api/v1/datasets/{collection['id']}"
    rejected = client.post(f"{base}/images/{first_image['id']}/rights", headers=admin, json={
        "action": "reject", "evidence_reference": "rights-review:denial-1",
        "reason": "The submitted permission record does not cover the proposed use.",
    })
    assert rejected.status_code == 200 and rejected.json()["rights_status"] == "REJECTED"
    assert client.post(f"{base}/images/{first_image['id']}/rights", headers=admin, json={
        "action": "verify", "evidence_reference": "permit:retry",
        "reason": "Retry after the previous rejection.",
    }).status_code == 409
    verified = client.post(f"{base}/images/{second_image['id']}/rights", headers=admin, json={
        "action": "verify", "evidence_reference": "permit:valid-2",
        "reason": "Specific permission was checked against the source record.",
    })
    assert verified.status_code == 200
    expired = client.post(f"{base}/images/{second_image['id']}/rights", headers=admin, json={
        "action": "expire", "evidence_reference": "permit:expiry-2",
        "reason": "The source authorization validity period has ended.",
    })
    assert expired.status_code == 200 and expired.json()["rights_status"] == "EXPIRED"
    history = client.get(f"{base}/images/{second_image['id']}/rights-history", headers=admin).json()
    assert [event["to_status"] for event in history] == ["VERIFIED", "EXPIRED"]


def test_readiness_excludes_private_files_that_no_longer_match_ingest_hash(client, tmp_path, monkeypatch):
    admin, _, _, collection, image = _setup_collection(client, tmp_path, monkeypatch, "file-integrity")
    db = next(client.app.dependency_overrides[get_db]())
    try:
        record = db.get(DatasetImage, UUID(image["id"]))
        stored_path = tmp_path / "private" / record.storage_key
        stored_path.write_bytes(b"replaced after import")
    finally:
        db.close()
    readiness = client.get(f"/api/v1/datasets/{collection['id']}/readiness", headers=admin).json()
    assert readiness["valid_images"] == 0
    assert readiness["missing_storage_files"] == 0
    assert readiness["corrupt_storage_files"] == 1
    assert readiness["eligible_for_future_release"] == 0


def test_revoked_rights_block_existing_field_worker_task_access(client, tmp_path, monkeypatch):
    admin, department_id, _, collection, image = _setup_collection(client, tmp_path, monkeypatch, "revoked-task")
    base = f"/api/v1/datasets/{collection['id']}"
    assert client.post(f"{base}/images/{image['id']}/rights", headers=admin, json={
        "action": "verify", "evidence_reference": "permit:revoked-task",
        "reason": "Source permission checked for annotation use.",
    }).status_code == 200
    worker = _identity(client, "governance-revoked-worker@example.in", UserRole.FIELD_WORKER, "Delhi")
    db = next(client.app.dependency_overrides[get_db]())
    try:
        worker_user = db.query(User).filter(User.email == "governance-revoked-worker@example.in").one()
        worker_user.department_id = department_id
        db.commit()
        worker_id = worker_user.id
    finally:
        db.close()
    task = client.post(f"{base}/annotation-tasks", headers=admin,
        json={"image_id": image["id"], "annotator_id": str(worker_id)}).json()
    assert client.post(f"{base}/images/{image['id']}/rights", headers=admin, json={
        "action": "revoke", "evidence_reference": "withdrawal:revoked-task",
        "reason": "The image owner's training permission was withdrawn.",
    }).status_code == 200
    assert client.get(f"/api/v1/datasets/annotation-tasks/{task['id']}/image", headers=worker).status_code == 404
    submission = client.post(f"/api/v1/datasets/annotation-tasks/{task['id']}/submission", headers=worker,
        json={"category_id": "LEAKAGE", "notes": "Visible water escaping from a pipe joint."})
    assert submission.status_code == 409
