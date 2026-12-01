from __future__ import annotations
from io import BytesIO
import json
from pathlib import Path
import pytest
from PIL import Image, ImageDraw
from PIL.PngImagePlugin import PngInfo
from ai.inspection.dataset.workflow import AnnotationRecord, governance_report, prepare_dataset, transition_annotation, write_preparation_outputs
from ai.inspection.evaluation.metrics import classification_report, recommend_task
from ai.inspection.evaluation.registry import append_candidate, append_candidate_transition, attach_artifact, create_candidate, get_candidate, transition_candidate

def image_bytes(seed: int) -> bytes:
    im=Image.new("RGB",(128,128),(80+seed%100,100,90)); d=ImageDraw.Draw(im)
    d.rectangle((seed%40,seed%40,100,110),outline=(255,255,255),width=4)
    out=BytesIO(); im.save(out,format="PNG"); return out.getvalue()

def record(image_id, rel, group, data, **overrides):
    import hashlib
    row={"image_id":image_id,"image_path":rel,"category_id":"LEAKAGE","annotation_status":"verified",
         "annotator_id":"annotator-1","annotation_timestamp":"2026-01-01T00:00:00Z",
         "image_source":"department_owned","source_license":"Department-owned",
         "source_permission_reference":"records:permission-123","consent_status":"not_required",
         "usage_rights_status":"approved","dataset_version":"dataset-1","group_id":group,
         "content_sha256":hashlib.sha256(data).hexdigest()}
    row.update(overrides); return row

def test_governance_does_not_accept_unknown_rights_and_reports_rejections():
    result=governance_report([
      {"annotation_status":"VERIFIED","category_id":"LEAKAGE","usage_rights_status":"approved","source_license":"Department-owned","source_permission_reference":"department-register:1","image_source":"department_owned"},
      {"annotation_status":"PENDING","category_id":"NOT_A_CLASS","usage_rights_status":"pending","source_license":"unknown","image_source":"citizen_complaint","consent_status":"missing","exclusion_reason":"no release"},
      {"annotation_status":"REJECTED","category_id":"TAP_DAMAGE","usage_rights_status":"approved","source_license":"CC-BY","source_permission_reference":"license-register:2","image_source":"approved_public","exclusion_reason":"annotation disagreement"},
    ])
    assert result["approved_images"]==1 and result["rejected_images"]==1
    assert result["awaiting_review"]==1 and result["missing_rights"]==1 and result["invalid_labels"]==1

def test_annotation_history_requires_taxonomy_and_independent_verifier():
    item=AnnotationRecord(image_id="i1",dataset_version="v1")
    item=transition_annotation(item,status="IN_PROGRESS",actor_id="a")
    with pytest.raises(ValueError,match="require a category"):
        transition_annotation(item,status="ANNOTATED",actor_id="a")
    item=transition_annotation(item,status="ANNOTATED",actor_id="a",category_id="UNCERTAIN")
    with pytest.raises(ValueError,match="differ"):
        transition_annotation(item,status="VERIFIED",actor_id="a")
    verified=transition_annotation(item,status="VERIFIED",actor_id="reviewer")
    assert verified.status=="VERIFIED" and verified.category_id=="UNCERTAIN" and len(verified.history)==3

def test_preparation_validates_images_excludes_duplicates_and_splits_groups_deterministically(tmp_path):
    rows=[]
    for i in range(12):
        data=image_bytes(i); rel=f"originals/{i}.png"; path=tmp_path/rel; path.parent.mkdir(exist_ok=True); path.write_bytes(data)
        rows.append(record(f"i{i}",rel,f"incident-{i//2}",data,category_id="LEAKAGE" if i%2 else "PIPE_DAMAGE"))
    # Exact duplicate is flagged and never silently removed from its source directory.
    (tmp_path/"originals/duplicate.png").write_bytes((tmp_path/"originals/0.png").read_bytes())
    rows.append(record("duplicate","originals/duplicate.png","incident-0",(tmp_path/"originals/duplicate.png").read_bytes()))
    manifest={"dataset_version":"dataset-1","records":rows}
    first=prepare_dataset(manifest,tmp_path,seed=17)
    second=prepare_dataset(manifest,tmp_path,seed=17)
    assert [r["split"] for r in first["records"]]==[r["split"] for r in second["records"]]
    assert first["exact_duplicates"]==1 and first["rejected_images"]==1
    groups={}
    for row in first["records"]: groups.setdefault(row["group_id"],set()).add(row["split"])
    assert all(len(splits)==1 for splits in groups.values())
    assert (tmp_path/"originals/duplicate.png").exists()
    write_preparation_outputs(first,tmp_path/"releases")
    release=json.loads((tmp_path/"releases"/"dataset-1"/"manifest.json").read_text())
    assert release["dataset_version"]=="dataset-1"
    assert len(release["records"])==first["eligible_images"]
    with pytest.raises(FileExistsError): write_preparation_outputs(first,tmp_path/"releases")

def test_preparation_rejects_unsafe_dataset_version_before_output_path_use(tmp_path):
    with pytest.raises(ValueError,match="safe immutable version"):
        prepare_dataset({"dataset_version":"../escape","records":[]},tmp_path)

def test_preparation_rejects_unknown_rights_and_corrupt_or_unsupported_files(tmp_path):
    (tmp_path/"bad.bin").write_bytes(b"not image")
    row=record("bad","bad.bin","g",b"not image",source_license="unknown")
    report=prepare_dataset({"dataset_version":"v","records":[row]},tmp_path)
    assert report["eligible_images"]==0 and report["rejected_images"]==1
    assert "validation failed" in report["rejected"][0]["reason"]

def test_near_duplicate_images_are_kept_in_the_same_split(tmp_path):
    original=image_bytes(17)
    image=Image.open(BytesIO(original)); metadata=PngInfo(); metadata.add_text("capture", "second-copy")
    changed=BytesIO(); image.save(changed,format="PNG",pnginfo=metadata); near=changed.getvalue()
    assert original!=near
    rows=[]
    for key,data in (("a",original),("b",near)):
        rel=f"{key}.png"; (tmp_path/rel).write_bytes(data)
        rows.append(record(key,rel,f"event-{key}",data))
    result=prepare_dataset({"dataset_version":"ds-near","records":rows},tmp_path)
    assert result["eligible_images"]==2
    assert result["suspected_near_duplicates"]>=1
    assert len({row["split"] for row in result["records"]})==1

def test_manifest_requires_source_rights_and_citizen_consent_reference():
    from ai.inspection.dataset.validation import validate_manifest
    base=record("rights","rights.png","group",image_bytes(4))
    base.update(split="training",perceptual_hash="0000000000000000",annotation_status="approved")
    missing=dict(base); missing.pop("source_license")
    with pytest.raises(Exception): validate_manifest({"dataset_version":"dataset-1","records":[missing]})
    citizen=dict(base,image_source="citizen_complaint",consent_status="documented",consent_reference=None)
    with pytest.raises(Exception,match="consent reference"):
        validate_manifest({"dataset_version":"dataset-1","records":[citizen]})

def test_metrics_are_per_class_and_refuse_non_test_data():
    report=classification_report(y_true=["LEAKAGE","LEAKAGE","PIPE_DAMAGE"],y_pred=["LEAKAGE","PIPE_DAMAGE","PIPE_DAMAGE"],
        labels=["LEAKAGE","PIPE_DAMAGE","TAP_DAMAGE"],dataset_version="v1",model_id="m1",model_version="1",
        records=[{"split":"testing","annotation_status":"verified","dataset_version":"v1"} for _ in range(3)],
        inference_ms=[5,7,9],model_size_bytes=100)
    assert report["per_class"]["LEAKAGE"]["recall"]==0.5
    assert report["accuracy"]==pytest.approx(2/3)
    assert report["per_class"]["TAP_DAMAGE"]["support"]==0
    assert report["class_imbalance"]["missing_classes"]==["TAP_DAMAGE"]
    assert report["confusion_matrix"]["values"]==[[1,1,0],[0,1,0],[0,0,0]]
    with pytest.raises(ValueError,match="held-out"):
        classification_report(y_true=["LEAKAGE"],y_pred=["LEAKAGE"],labels=["LEAKAGE"],dataset_version="v",model_id="m",model_version="1",split="training")
    assert recommend_task("UNCERTAIN")["task"]=="human_review"

def test_registry_requires_matching_evaluation_and_traceable_artifact(tmp_path):
    item=create_candidate(name="Baseline",version="1",architecture="small-cnn",task_type="classification",
                          categories=["LEAKAGE"],dataset_version="ds-1",training_config={"seed":7})
    trained=transition_candidate(item,"TRAINED")
    with pytest.raises(ValueError,match="Invalid model registry transition"):
        transition_candidate(trained,"EVALUATED",evaluation_report={"dataset_version":"other","model_id":item["model_id"]})
    evaluation={"dataset_version":"ds-1","model_id":item["model_id"],"model_version":"1","report_location":"reports/eval.json"}
    with pytest.raises(ValueError,match="artifact SHA"):
        transition_candidate(trained,"APPROVED_FOR_TESTING",reviewer_id="admin",reviewer_role="SUPER_ADMIN",approval_reference="ticket-1",rationale="reviewed")
    artifact=tmp_path/"model-artifact.bin"; artifact.write_bytes(b"synthetic test artifact")
    trained=attach_artifact(trained,artifact)
    with pytest.raises(ValueError,match="authorized reviewer"):
        transition_candidate(trained,"APPROVED_FOR_TESTING",reviewer_id="admin",reviewer_role="CITIZEN",approval_reference="ticket-1",rationale="reviewed")
    approved=transition_candidate(trained,"APPROVED_FOR_TESTING",reviewer_id="admin",reviewer_role="SUPER_ADMIN",approval_reference="ticket-1",rationale="reviewed test protocol")
    assert approved["status"]=="APPROVED_FOR_TESTING"
    evaluated=transition_candidate(approved,"EVALUATED",evaluation_report=evaluation)
    artifact.write_bytes(b"changed after registration")
    with pytest.raises(ValueError,match="SHA-256 changed"):
        transition_candidate(trained,"APPROVED_FOR_TESTING",reviewer_id="admin",reviewer_role="SUPER_ADMIN",approval_reference="ticket-1",rationale="reviewed test review")
    path=tmp_path/"registry.jsonl"; append_candidate(path,item)
    with pytest.raises(ValueError,match="already exists"): append_candidate(path,item)

def test_registry_appends_lifecycle_snapshots_without_overwriting_artifact(tmp_path):
    item=create_candidate(name="Baseline",version="1",architecture="small-cnn",task_type="classification",
        categories=["LEAKAGE"],dataset_version="ds-1",training_config={"seed":7})
    path=tmp_path/"registry.jsonl"; append_candidate(path,item)
    trained=transition_candidate(item,"TRAINED")
    append_candidate_transition(path,trained)
    assert get_candidate(path,item["model_id"])["status"]=="TRAINED"
    with pytest.raises(ValueError,match="valid lifecycle"):
        append_candidate_transition(path,trained)

def test_unapproved_configured_model_remains_demo_only(tmp_path,monkeypatch):
    from app.core.config import settings
    from app.services.vision.pipeline import VisionPipeline
    artifact=tmp_path/"candidate.pt"; artifact.write_bytes(b"not a model")
    monkeypatch.setattr(settings,"vision_model_path",str(artifact))
    monkeypatch.setattr(settings,"vision_model_approved",False)
    monkeypatch.setattr(settings,"vision_model_approved_sha256",None)
    monkeypatch.setattr(settings,"vision_model_approval_reference",None)
    engine=VisionPipeline()
    assert engine._load_model() is False
    assert "no explicit" in engine._model_error

