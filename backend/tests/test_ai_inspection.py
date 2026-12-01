from io import BytesIO

import pytest
from PIL import Image, ImageFilter

from ai.inspection.dataset.validation import validate_manifest
from ai.inspection.preprocessing.image_quality import assess_image_quality
from ai.inspection.taxonomy import BY_ID, CATEGORIES
from app.core.security import hash_password
from app.db import get_db
from app.models.entities import AIInspectionReview, Assignment, AuditLog, Department, DepartmentJurisdiction, FieldWorker, Jurisdiction, User, UserJurisdiction, UserRole
from conftest import login, png_fixture_bytes, register


def _fixture_record(**overrides):
    record = {
        "image_id": "img-1", "split": "training", "image_path": "images/img-1.png",
        "category_id": "LEAKAGE", "annotation_status": "approved", "annotator_id": "reviewer-1",
        "annotation_timestamp": "2026-01-01T00:00:00Z", "image_source": "approved_public",
        "source_license": "CC-BY-4.0", "source_permission_reference": "permission-register:entry-1",
        "consent_status": "not_required", "consent_reference": None, "usage_rights_status": "approved", "dataset_version": "v1",
        "content_sha256": "a" * 64, "perceptual_hash": "0000000000000000",
    }
    record.update(overrides)
    return record


def _make_identity(client, email, role, area="Delhi"):
    db = next(client.app.dependency_overrides[get_db]())
    try:
        jurisdiction = db.query(Jurisdiction).filter(Jurisdiction.name == area).first()
        if jurisdiction is None:
            jurisdiction = Jurisdiction(code=f"ai-{area.lower()}", name=area, level="legacy")
            db.add(jurisdiction)
            db.flush()
        user = User(full_name=email.split("@")[0], email=email, password_hash=hash_password("secure-password-123"), role=role, jurisdiction=jurisdiction.name, is_verified=True)
        db.add(user)
        db.flush()
        db.add(UserJurisdiction(user_id=user.id, jurisdiction_id=jurisdiction.id, is_primary=True))
        if role == UserRole.DEPARTMENT_ADMIN:
            department = Department(code=f"ai-dept-{email.split('@')[0]}", name=f"AI Department {email.split('@')[0]}")
            db.add(department)
            db.flush()
            db.add(DepartmentJurisdiction(department_id=department.id, jurisdiction_id=jurisdiction.id))
            user.department_id = department.id
        elif role == UserRole.FIELD_WORKER:
            db.add(FieldWorker(user_id=user.id, employee_code=f"AI-FW-{email.split('@')[0]}", zone=area))
        db.commit()
    finally:
        db.close()
    return login(client, email)


def _complaint_with_image(client, headers):
    complaint = client.post("/api/v1/complaints", headers=headers, json={
        "title": "Visible pipe leakage near public park",
        "description": "Water is visibly escaping from a supply pipe at the public park entrance.",
        "category": "leakage", "address": "Public park entrance, Delhi",
    })
    assert complaint.status_code == 201, complaint.text
    image = client.post(f"/api/v1/complaints/{complaint.json()['id']}/images", headers=headers, files={"file": ("inspection.png", png_fixture_bytes(), "image/png")})
    assert image.status_code == 201, image.text
    return complaint.json(), image.json()


def test_damage_taxonomy_has_stable_descriptive_uncertain_category():
    assert len(BY_ID) == len(CATEGORIES) == 10
    assert BY_ID["UNCERTAIN"].label == "Uncertain"
    assert BY_ID["PIPE_DAMAGE"].qualifies and BY_ID["PIPE_DAMAGE"].does_not_qualify
    from app.core.config import Settings
    legacy = Settings(vision_model_labels=["visible_water_leakage", "waterlogging"])
    assert legacy.vision_model_labels == ["LEAKAGE", "WATERLOGGING"]


def test_dataset_manifest_rejects_invalid_category_paths_and_consent():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        validate_manifest({"dataset_version":"v1", "records":[_fixture_record(category_id="LEAK") ]})
    with pytest.raises(ValidationError):
        validate_manifest({"dataset_version":"v1", "records":[_fixture_record(image_path="../../private/image.png") ]})
    citizen = _fixture_record(image_source="citizen_complaint", consent_status="missing")
    with pytest.raises(ValidationError):
        validate_manifest({"dataset_version":"v1", "records":[citizen]})


def test_dataset_manifest_rejects_exact_and_near_duplicate_split_leakage():
    first = _fixture_record()
    exact = _fixture_record(image_id="img-2", split="testing", image_path="images/img-2.png")
    with pytest.raises(ValueError, match="identical image"):
        validate_manifest({"dataset_version":"v1", "records":[first, exact]})
    near = _fixture_record(image_id="img-3", split="testing", image_path="images/img-3.png", content_sha256="b" * 64, perceptual_hash="8000000000000000")
    with pytest.raises(ValueError, match="near-duplicate"):
        validate_manifest({"dataset_version":"v1", "records":[first, near]})


def test_opencv_quality_assessment_distinguishes_blur_dark_bright_corrupt_and_valid():
    def encode(image):
        output = BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()
    checker = Image.new("RGB", (160, 160))
    pixels = checker.load()
    for y in range(160):
        for x in range(160):
            value = 220 if (x // 8 + y // 8) % 2 else 35
            pixels[x, y] = (value, value, value)
    valid = assess_image_quality(encode(checker))
    assert valid.assessment_available and valid.is_usable is True
    blurry = assess_image_quality(encode(checker.filter(ImageFilter.GaussianBlur(radius=8))))
    assert blurry.is_usable is False and any("focus" in item for item in blurry.warnings)
    dark = assess_image_quality(encode(Image.new("RGB", (160, 160), (2, 2, 2))))
    assert dark.is_usable is False and any("dark" in item for item in dark.warnings)
    bright = assess_image_quality(encode(Image.new("RGB", (160, 160), (255, 255, 255))))
    assert bright.is_usable is False and any("bright" in item for item in bright.warnings)
    corrupted = assess_image_quality(b"not an image")
    assert corrupted.assessment_available and corrupted.is_usable is False


def test_demo_inspection_persists_quality_and_never_changes_complaint_status(client):
    owner = _make_identity(client, "inspection-owner@example.in", UserRole.CITIZEN)
    complaint, image = _complaint_with_image(client, owner)
    created = client.post(f"/api/v1/vision/complaints/{complaint['id']}/images/{image['id']}/inspections", headers=owner)
    assert created.status_code == 201, created.text
    result = created.json()
    assert result["model_type"] == "demo" and result["predicted_category"] is None and result["confidence"] is None
    assert result["review_status"] == "not_applicable"
    assert result["image_quality"]["assessment_available"] is True
    assert result["human_review_required"] is False
    assert result["inference_timestamp"]
    assert result["prediction_payload"]["human_review_required"] is False
    history = client.get(f"/api/v1/vision/complaints/{complaint['id']}/inspections", headers=owner).json()
    assert "storage_key" not in result and "storage_key" not in history[0]
    assert "/images/" in history[0]["image_url"] and "uploads" not in history[0]["image_url"]
    assert client.get(f"/api/v1/complaints/{complaint['id']}", headers=owner).json()["status"] == "submitted"
    assert len(history) == 1
    assert client.get(f"/api/v1/vision/inspections/{result['id']}", headers=owner).status_code == 200


def test_low_confidence_classifier_abstains_and_requires_human_review(monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace
    from ai.inspection.inference.base import EnginePrediction
    from app.services.vision.pipeline import PreparedImage, VisionPipeline
    from ai.inspection.taxonomy import supported_category_ids

    class FakeScalar:
        def __init__(self, value): self.value = value
        def item(self): return self.value

    class FakeTensor:
        def __init__(self, values): self.values = values
        def __getitem__(self, index): return FakeScalar(self.values[index])
        def tolist(self): return self.values

    class FakeLogits:
        ndim = 2
        def __init__(self, values): self.shape = (1, len(values)); self.values = values
        def __getitem__(self, index): return FakeTensor(self.values)

    class FakeTorch:
        def inference_mode(self): return nullcontext()
        def is_tensor(self, value): return isinstance(value, FakeLogits)
        def softmax(self, _row, dim): return FakeTensor([0.40, 0.30, *([0.30 / (len(supported_category_ids()) - 2)] * (len(supported_category_ids()) - 2))])
        def argmax(self, values, dim=None): return SimpleNamespace(item=lambda: max(range(len(values.values)), key=values.values.__getitem__))
        def topk(self, values, k): return SimpleNamespace(indices=FakeTensor(sorted(range(len(values.values)), key=values.values.__getitem__, reverse=True)[:k]))

    pipeline = VisionPipeline()
    monkeypatch.setattr(pipeline, "validate_and_preprocess", lambda _content, _mime: PreparedImage(object(), 128, 128))
    pipeline._torch = FakeTorch()
    pipeline._model = lambda _tensor: FakeLogits([0.0] * len(supported_category_ids()))
    pipeline._model_name = "test-only-classifier"
    result = pipeline.analyze(png_fixture_bytes(), "image/png")
    assert result.status == "needs_review"
    assert result.predicted_category is None
    assert result.confidence == pytest.approx(0.40)
    assert result.human_review_required is True


def test_registry_artifact_is_required_before_runtime_model_loading(monkeypatch, tmp_path):
    from app.core.config import settings
    from app.services.vision.pipeline import VisionPipeline

    model = tmp_path / "candidate.ts"
    model.write_bytes(b"candidate")
    monkeypatch.setattr(settings, "vision_model_path", str(model))
    monkeypatch.setattr(settings, "vision_model_approved", True)
    monkeypatch.setattr(settings, "vision_model_approved_sha256", __import__("hashlib").sha256(b"candidate").hexdigest())
    monkeypatch.setattr(settings, "vision_model_approval_reference", "review-ref")
    monkeypatch.setattr(settings, "vision_model_registry_path", None)
    monkeypatch.setattr(settings, "vision_model_registry_id", None)
    pipeline = VisionPipeline()
    assert pipeline._load_model() is False
    assert "registry candidate" in (pipeline._model_error or "")


def test_runtime_loader_rejects_model_artifact_hash_drift(monkeypatch, tmp_path):
    import hashlib
    from app.core.config import settings
    from app.services.vision.pipeline import VisionPipeline

    artifact = tmp_path / "candidate.ts"
    original = b"registered artifact bytes"
    artifact.write_bytes(b"changed after registry review")
    monkeypatch.setattr(settings, "vision_model_path", str(artifact))
    monkeypatch.setattr(settings, "vision_model_approved", True)
    monkeypatch.setattr(settings, "vision_model_approved_sha256", hashlib.sha256(original).hexdigest())
    monkeypatch.setattr(settings, "vision_model_approval_reference", "review-ref")
    monkeypatch.setattr(settings, "vision_model_registry_path", str(tmp_path / "registry.jsonl"))
    monkeypatch.setattr(settings, "vision_model_registry_id", "model-123")
    pipeline = VisionPipeline()
    assert pipeline._load_model() is False
    assert "SHA-256" in (pipeline._model_error or "")


def test_inspection_access_review_audit_and_scoped_analytics(client):
    owner = _make_identity(client, "review-owner@example.in", UserRole.CITIZEN)
    admin = _make_identity(client, "review-admin@example.in", UserRole.DEPARTMENT_ADMIN)
    other = _make_identity(client, "review-other@example.in", UserRole.CITIZEN)
    complaint, image = _complaint_with_image(client, owner)
    created = client.post(f"/api/v1/vision/complaints/{complaint['id']}/images/{image['id']}/inspections", headers=owner).json()
    assert client.get(f"/api/v1/vision/complaints/{complaint['id']}/inspections", headers=other).status_code == 403
    assert client.get(f"/api/v1/vision/inspections/{created['id']}", headers=other).status_code == 403
    assert client.post(f"/api/v1/vision/inspections/{created['id']}/reviews", headers=owner, json={"review_status":"uncertain"}).status_code == 403
    reviewed = client.post(f"/api/v1/vision/inspections/{created['id']}/reviews", headers=admin, json={"review_status":"uncertain", "reviewer_notes":"Insufficient visible evidence for a category."})
    assert reviewed.status_code == 201, reviewed.text
    assert reviewed.json()["confirmed_category"] == "UNCERTAIN"
    queue = client.get("/api/v1/vision/reviews?status=uncertain", headers=admin)
    assert queue.status_code == 200 and queue.json()[0]["reviews"][0]["reviewer_notes"].startswith("Insufficient")
    analytics = client.get("/api/v1/vision/analytics", headers=admin)
    assert analytics.status_code == 200
    assert analytics.json()["total_inspections"] == 1
    assert analytics.json()["uncertain_reviews"] == 1
    assert analytics.json()["demo_inspections"] == 1 and analytics.json()["model_inspections"] == 0
    assert client.get("/api/v1/vision/analytics", headers=owner).status_code == 403
    db = next(client.app.dependency_overrides[get_db]())
    try:
        assert db.query(AIInspectionReview).count() == 1
        assert db.query(AuditLog).filter(AuditLog.action == "ai_inspection.reviewed").count() == 1
    finally:
        db.close()


def test_field_worker_sees_only_assigned_complaint_inspections(client):
    owner = _make_identity(client, "assigned-owner@example.in", UserRole.CITIZEN)
    worker = _make_identity(client, "assigned-worker@example.in", UserRole.FIELD_WORKER)
    other_worker = _make_identity(client, "unassigned-worker@example.in", UserRole.FIELD_WORKER)
    admin = _make_identity(client, "assignment-admin@example.in", UserRole.DEPARTMENT_ADMIN)
    complaint, image = _complaint_with_image(client, owner)
    inspection = client.post(f"/api/v1/vision/complaints/{complaint['id']}/images/{image['id']}/inspections", headers=owner).json()
    db = next(client.app.dependency_overrides[get_db]())
    try:
        complaint_record = db.get(__import__("app.models.entities", fromlist=["Complaint"]).Complaint, __import__("uuid").UUID(complaint["id"]))
        worker_user = db.query(User).filter(User.email == "assigned-worker@example.in").one()
        profile = db.query(FieldWorker).filter(FieldWorker.user_id == worker_user.id).one()
        admin_user = db.query(User).filter(User.email == "assignment-admin@example.in").one()
        db.add(Assignment(complaint_id=complaint_record.id, jurisdiction_id=complaint_record.jurisdiction_id, field_worker_id=profile.id, field_worker_user_id=worker_user.id, assigned_by_id=admin_user.id))
        db.commit()
    finally:
        db.close()
    assert len(client.get(f"/api/v1/vision/complaints/{complaint['id']}/inspections", headers=worker).json()) == 1
    assert client.get(f"/api/v1/vision/complaints/{complaint['id']}/inspections", headers=other_worker).status_code == 403
    assert client.post(f"/api/v1/vision/inspections/{inspection['id']}/reviews", headers=worker, json={"review_status":"uncertain"}).status_code == 403


def test_admin_inspection_queries_are_jurisdiction_scoped(client):
    owner = _make_identity(client, "mumbai-inspection-owner@example.in", UserRole.CITIZEN, "Mumbai")
    delhi_admin = _make_identity(client, "delhi-inspection-admin@example.in", UserRole.DEPARTMENT_ADMIN, "Delhi")
    complaint, image = _complaint_with_image(client, owner)
    inspection = client.post(f"/api/v1/vision/complaints/{complaint['id']}/images/{image['id']}/inspections", headers=owner).json()
    assert client.get(f"/api/v1/vision/complaints/{complaint['id']}/inspections", headers=delhi_admin).status_code == 403
    assert client.post(f"/api/v1/vision/inspections/{inspection['id']}/reviews", headers=delhi_admin, json={"review_status":"uncertain"}).status_code == 403
    assert client.get("/api/v1/vision/reviews", headers=delhi_admin).json() == []
    analytics = client.get("/api/v1/vision/analytics", headers=delhi_admin)
    assert analytics.status_code == 200 and analytics.json()["total_inspections"] == 0


def test_quality_assessment_unavailable_does_not_block_complaint_image_upload(client, monkeypatch):
    citizen = _make_identity(client, "quality-unavailable@example.in", UserRole.CITIZEN)
    response = client.post("/api/v1/complaints", headers=citizen, json={"title":"Pipe leak at a public park", "description":"Water is visibly escaping from a public water pipe.", "category":"leakage", "address":"Public park, Delhi"})
    assert response.status_code == 201
    monkeypatch.setattr("app.api.v1.complaints.assess_image_quality", lambda _content: (_ for _ in ()).throw(RuntimeError("assessment unavailable")))
    uploaded = client.post(f"/api/v1/complaints/{response.json()['id']}/images", headers=citizen, files={"file": ("evidence.png", png_fixture_bytes(), "image/png")})
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()["quality_assessment"]["assessment_available"] is False
