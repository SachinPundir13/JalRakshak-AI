from io import BytesIO
import json
import zipfile
from uuid import UUID, uuid4

from PIL import Image

from app.core.config import settings
from app.db import get_db
from app.models.entities import AuditLog, DatasetImage, Department, User, UserRole
from conftest import login
from test_dataset_collections_api import _create, _tenant
from test_jurisdiction_security import _identity


def _png(color=(40, 120, 80)):
    output = BytesIO()
    Image.new("RGB", (96, 96), color).save(output, format="PNG")
    return output.getvalue()


def _zip_bundle(source_organization, *, image_bytes=None, image_path="images/pipe.png", source_type="municipal_water_department", consent=None):
    image_bytes = image_bytes if image_bytes is not None else _png()
    row = {
        "image_path": image_path,
        "source_organization": source_organization,
        "source_type": source_type,
        "source_reference": "work-order:authorized-2026-11",
        "source_license": "Department-owned pending verification",
        "permission_reference": "register:permission-2026-11",
        "intended_usage": "training and evaluation",
        "restrictions": [],
        "group_id": f"capture:{uuid4()}",
    }
    if consent:
        row.update(consent)
    output = BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps({"dataset_version": f"batch-{uuid4().hex[:10]}", "records": [row]}))
        archive.writestr(image_path, image_bytes)
    return output.getvalue()


def _upload(client, headers, collection_id, data):
    return client.post(
        f"/api/v1/datasets/{collection_id}/imports",
        headers=headers,
        files={"archive": ("department-batch.zip", data, "application/zip")},
    )


def _department_name(client, email):
    db = next(client.app.dependency_overrides[get_db]())
    try:
        return db.query(Department.name).join(User, Department.id == User.department_id).filter(
            User.email == email).one()[0]
    finally:
        db.close()


def test_authenticated_import_persists_private_image_metadata_and_downloads(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "dataset_storage_dir", str(tmp_path / "private-dataset-store"))
    email = "dataset-import-admin@example.in"
    headers, department_id, jurisdiction_id = _tenant(client, email, "Delhi")
    collection = _create(client, headers, department_id, jurisdiction_id, "Import-ready images").json()
    source = _png()
    imported = _upload(client, headers, collection["id"], _zip_bundle(_department_name(client, email), image_bytes=source))
    assert imported.status_code == 201, imported.text
    summary = imported.json()
    assert summary["status"] == "COMPLETED"
    assert (summary["submitted_count"], summary["accepted_count"], summary["rejected_count"]) == (1, 1, 0)
    assert summary["summary"]["training_eligible_images"] == 0
    image_list = client.get(f"/api/v1/datasets/{collection['id']}/images", headers=headers)
    assert image_list.status_code == 200 and len(image_list.json()) == 1
    image = image_list.json()[0]
    assert image["rights_status"] == "PENDING_VERIFICATION"
    assert image["annotation_status"] == "PENDING"
    assert "storage_key" not in image and "image_path" not in image
    assert image["content_sha256"]
    assert client.get(f"/api/v1/datasets/{collection['id']}/imports/{summary['id']}", headers=headers).json()["id"] == summary["id"]
    assert client.get(f"/api/v1/datasets/{collection['id']}/images/{image['id']}", headers=headers).status_code == 200
    downloaded = client.get(f"/api/v1/datasets/{collection['id']}/images/{image['id']}/download", headers=headers)
    assert downloaded.status_code == 200 and downloaded.content == source
    assert downloaded.headers["content-type"] == "image/png"
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    assert downloaded.headers["cache-control"] == "private, no-store"
    assert f"{tmp_path}" not in downloaded.headers.get("content-disposition", "")
    db = next(client.app.dependency_overrides[get_db]())
    try:
        events = db.query(AuditLog).filter(AuditLog.entity_id == image["id"]).all()
        assert any(row.action == "dataset_image.accepted" for row in events)
        assert any(row.action == "dataset_image.downloaded" for row in events)
        assert all(source.hex() not in json.dumps(row.details) for row in events)
        stored = db.query(DatasetImage).filter(DatasetImage.id == UUID(image["id"])).one()
        assert (tmp_path / "private-dataset-store" / stored.storage_key).read_bytes() == source
    finally:
        db.close()


def test_collection_import_and_image_resources_are_isolated_by_tenant(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "dataset_storage_dir", str(tmp_path / "private"))
    owner_email, other_email = "dataset-import-owner@example.in", "dataset-import-other@example.in"
    owner, department_id, jurisdiction_id = _tenant(client, owner_email, "Delhi")
    other, other_department, other_jurisdiction = _tenant(client, other_email, "Mumbai")
    owned = _create(client, owner, department_id, jurisdiction_id, "Owner dataset").json()
    other_collection = _create(client, other, other_department, other_jurisdiction, "Other dataset").json()
    created = _upload(client, owner, owned["id"], _zip_bundle(_department_name(client, owner_email)))
    assert created.status_code == 201, created.text
    image_id = client.get(f"/api/v1/datasets/{owned['id']}/images", headers=owner).json()[0]["id"]
    import_id = created.json()["id"]
    assert _upload(client, other, owned["id"], _zip_bundle(_department_name(client, other_email))).status_code == 404
    assert client.get(f"/api/v1/datasets/{other_collection['id']}/imports/{import_id}", headers=other).status_code == 404
    assert client.get(f"/api/v1/datasets/{other_collection['id']}/images/{image_id}", headers=other).status_code == 404
    assert client.get(f"/api/v1/datasets/{other_collection['id']}/images/{image_id}/download", headers=other).status_code == 404
    assert client.get(f"/api/v1/datasets/{owned['id']}/imports/{import_id}").status_code == 401
    citizen = _identity(client, "dataset-import-citizen@example.in", UserRole.CITIZEN)
    worker = _identity(client, "dataset-import-worker@example.in", UserRole.FIELD_WORKER)
    assert _upload(client, citizen, owned["id"], _zip_bundle(_department_name(client, owner_email))).status_code == 403
    assert _upload(client, worker, owned["id"], _zip_bundle(_department_name(client, owner_email))).status_code == 403


def test_super_admin_import_is_limited_by_collection_department_jurisdiction_link(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "dataset_storage_dir", str(tmp_path / "private"))
    email = "dataset-import-super-target@example.in"
    department_admin, department_id, jurisdiction_id = _tenant(client, email, "Delhi")
    collection = _create(client, department_admin, department_id, jurisdiction_id, "Super target dataset").json()
    root = _identity(client, "dataset-import-super@example.in", UserRole.SUPER_ADMIN, None)
    result = _upload(client, root, collection["id"], _zip_bundle(_department_name(client, email)))
    assert result.status_code == 201, result.text
    assert result.json()["accepted_count"] == 1


def test_exact_duplicate_across_imports_is_rejected_and_audited(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "dataset_storage_dir", str(tmp_path / "private"))
    email = "dataset-import-duplicate@example.in"
    headers, department_id, jurisdiction_id = _tenant(client, email, "Delhi")
    collection = _create(client, headers, department_id, jurisdiction_id, "Duplicate review").json()
    bundle = _zip_bundle(_department_name(client, email))
    first = _upload(client, headers, collection["id"], bundle)
    second = _upload(client, headers, collection["id"], bundle)
    assert first.status_code == second.status_code == 201
    assert first.json()["accepted_count"] == 1
    assert second.json()["accepted_count"] == 0
    assert second.json()["duplicate_count"] == 1
    assert second.json()["summary"]["training_eligible_images"] == 0
    db = next(client.app.dependency_overrides[get_db]())
    try:
        event = db.query(AuditLog).filter(
            AuditLog.entity_type == "dataset_import", AuditLog.entity_id == second.json()["id"],
            AuditLog.action == "dataset_import.duplicates_detected",
        ).one()
        assert event.details["duplicate_count"] == 1
        assert db.query(DatasetImage).filter(DatasetImage.collection_id == UUID(collection["id"])).count() == 1
    finally:
        db.close()


def test_invalid_archive_paths_and_citizen_media_consent_remain_pending_or_rejected(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "dataset_storage_dir", str(tmp_path / "private"))
    email = "dataset-import-consent@example.in"
    headers, department_id, jurisdiction_id = _tenant(client, email, "Delhi")
    collection = _create(client, headers, department_id, jurisdiction_id, "Consent test").json()
    department = _department_name(client, email)
    path_attack = _upload(client, headers, collection["id"], _zip_bundle(department, image_path="..\\..\\escape.png"))
    assert path_attack.status_code == 201
    assert path_attack.json()["accepted_count"] == 0
    assert path_attack.json()["rejected_count"] >= 1
    assert "escape.png" not in json.dumps(path_attack.json())
    no_consent = _upload(client, headers, collection["id"], _zip_bundle(
        department, image_path="citizen.png", source_type="citizen_complaint",
    ))
    assert no_consent.status_code == 201 and no_consent.json()["accepted_count"] == 0
    consented = _upload(client, headers, collection["id"], _zip_bundle(
        department, image_path="consented.png", source_type="citizen_complaint",
        consent={"consent_status": "documented", "consent_reference": "purpose-consent:approved-record"},
    ))
    assert consented.status_code == 201 and consented.json()["accepted_count"] == 1
    image = client.get(f"/api/v1/datasets/{collection['id']}/images", headers=headers).json()[0]
    assert image["rights_status"] == "PENDING_VERIFICATION"
    assert image["consent_status"] == "documented"
    assert image["consent_reference"] == "purpose-consent:approved-record"


def test_import_processing_failure_is_recorded_and_staging_is_cleaned(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "dataset_storage_dir", str(tmp_path / "private"))
    email = "dataset-import-failure@example.in"
    headers, department_id, jurisdiction_id = _tenant(client, email, "Delhi")
    collection = _create(client, headers, department_id, jurisdiction_id, "Failure handling").json()
    def fail_after_validation(*args, **kwargs):
        raise OSError("private storage unavailable")
    monkeypatch.setattr("app.api.v1.datasets._persist_import_images", fail_after_validation)
    response = _upload(client, headers, collection["id"], _zip_bundle(_department_name(client, email)))
    assert response.status_code == 503
    imports = client.get(f"/api/v1/datasets/{collection['id']}/imports", headers=headers).json()
    assert len(imports) == 1 and imports[0]["status"] == "FAILED"
    assert imports[0]["summary"]["failure"] == "import_processing_failed"
    assert list((tmp_path / "private").glob(".processing-*")) == []
    assert list((tmp_path / "private").glob(".staging-*")) == []


def test_compressed_upload_limit_and_import_rate_limit(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "dataset_storage_dir", str(tmp_path / "private"))
    email = "dataset-import-limits@example.in"
    headers, department_id, jurisdiction_id = _tenant(client, email, "Delhi")
    collection = _create(client, headers, department_id, jurisdiction_id, "Limit checks").json()
    monkeypatch.setattr(settings, "dataset_import_max_archive_bytes", 10)
    large = _upload(client, headers, collection["id"], b"x" * 100)
    assert large.status_code == 413
    monkeypatch.setattr(settings, "dataset_import_max_archive_bytes", 1024 * 1024)
    monkeypatch.setattr(settings, "dataset_import_rate_limit", 2)
    ok = _upload(client, headers, collection["id"], _zip_bundle(_department_name(client, email)))
    limited = _upload(client, headers, collection["id"], _zip_bundle(_department_name(client, email)))
    assert ok.status_code == 201
    assert limited.status_code == 429 and limited.headers.get("retry-after")
