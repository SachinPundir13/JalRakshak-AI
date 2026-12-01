from __future__ import annotations
from io import BytesIO
import json, zipfile
from PIL import Image
import pytest
from ai.inspection.dataset.acquisition import (
    append_near_duplicate_decision, append_rights_decision, effective_rights_status, import_zip, release_manifest_records,
)
from ai.inspection.dataset.readiness import ReadinessThresholds, assess_readiness
from ai.inspection.dataset.annotation_qc import (
    AnnotationCase, add_independent_review, adjudicate, annotation_quality_report, append_case_snapshot,
    create_annotation_case, read_assigned_image,
    reject_annotation, request_reannotation, submit_annotation,
)

def png_bytes(color=(20,150,80)):
    out=BytesIO(); Image.new("RGB",(96,96),color).save(out,format="PNG"); return out.getvalue()

def zip_bundle(rows, files):
    out=BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json",json.dumps({"dataset_version":"dept-v1","records":rows}))
        for name,data in files.items(): z.writestr(name,data)
    return out.getvalue()

def metadata(image_path, **overrides):
    row={"image_path":image_path,"source_organization":"Municipal Water Department",
         "source_type":"municipal_water_department","source_reference":"work-order:MWD-42",
         "source_license":"Department-owned","permission_reference":"resolution:12/2026",
         "intended_usage":"training and evaluation","restrictions":[],"group_id":f"capture:{image_path}"}
    row.update(overrides); return row

def test_department_zip_import_stores_private_generated_names_and_rights_pending(tmp_path):
    source=png_bytes(); result=import_zip(zip_bundle([metadata("incoming/leak.png")],{"incoming/leak.png":source}),
        storage_root=tmp_path/"private",records_file=tmp_path/"registry"/"records.jsonl",uploader_id="dept-operator")
    assert result["successfully_imported"]==1 and result["training_eligible_images"]==0
    row=result["imported_records"][0]
    assert row["rights_status"]=="PENDING_VERIFICATION" and row["annotation_status"]=="PENDING"
    assert "storage_key" not in row and str(tmp_path) not in json.dumps(result)
    stored=list((tmp_path/"private"/"dept-v1").glob("*.png"))
    assert len(stored)==1 and stored[0].read_bytes()==source
    intake=json.loads((tmp_path/"registry"/"records.jsonl").read_text().splitlines()[0])
    case=create_annotation_case(intake,storage_root=tmp_path/"private",assigned_annotator_id="worker-1",assigned_by_id="admin-1")
    with pytest.raises(PermissionError):
        read_assigned_image(case,actor_id="worker-2",intake_records=tmp_path/"registry"/"records.jsonl",storage_root=tmp_path/"private")
    assert read_assigned_image(case,actor_id="worker-1",intake_records=tmp_path/"registry"/"records.jsonl",storage_root=tmp_path/"private")==source

def test_zip_path_traversal_corruption_and_size_limits_are_rejected(tmp_path):
    payload=zip_bundle([metadata("../escape.png")],{"../escape.png":png_bytes()})
    result=import_zip(payload,storage_root=tmp_path/"store",records_file=tmp_path/"records.jsonl",uploader_id="ops")
    assert result["successfully_imported"]==0
    assert any("unsafe archive path" in row["reason"] for row in result["rejected_files"])
    corrupt=import_zip(b"not a zip",storage_root=tmp_path/"store",records_file=tmp_path/"records.jsonl",uploader_id="ops")
    assert corrupt["invalid_image_files"]==1 and "corrupt ZIP" in corrupt["rejected_files"][0]["reason"]
    oversized=import_zip(b"x"*100,storage_root=tmp_path/"store",records_file=tmp_path/"records.jsonl",uploader_id="ops",limits={"max_archive_bytes":10})
    assert "compressed size limit" in oversized["rejected_files"][0]["reason"]
    count_limit=import_zip(zip_bundle([metadata("a.png"),metadata("b.png")],{"a.png":png_bytes((1,2,3)),"b.png":png_bytes((4,5,6))}),
        storage_root=tmp_path/"store",records_file=tmp_path/"records.jsonl",uploader_id="ops",limits={"max_images":1})
    assert "image-count limit" in count_limit["rejected_files"][0]["reason"]

def test_zip_rejects_absolute_drive_special_and_nested_archive_entries(tmp_path):
    for unsafe in ("/absolute.png", "C:\\absolute.png", "\\\\server\\share.png", "safe\\x00.png"):
        result=import_zip(zip_bundle([metadata(unsafe)],{unsafe:png_bytes()}),
            storage_root=tmp_path/"store",records_file=tmp_path/"records.jsonl",uploader_id="ops")
        assert result["successfully_imported"]==0
    # ZIP Unix mode encodes a FIFO, not a regular file; it must never be written.
    special=BytesIO()
    with zipfile.ZipFile(special,"w") as archive:
        archive.writestr("manifest.json",json.dumps({"dataset_version":"special-v1","records":[]}))
        info=zipfile.ZipInfo("pipe.png"); info.create_system=3; info.external_attr=(0o010600<<16)
        archive.writestr(info,png_bytes())
    result=import_zip(special.getvalue(),storage_root=tmp_path/"special",records_file=tmp_path/"special.jsonl",uploader_id="ops")
    assert result["successfully_imported"]==0
    nested=zip_bundle([metadata("nested.png")],{"nested.png":zip_bundle([], {})})
    result=import_zip(nested,storage_root=tmp_path/"nested",records_file=tmp_path/"nested.jsonl",uploader_id="ops")
    assert result["successfully_imported"]==0
    assert any("nested archives" in row["reason"] for row in result["rejected_files"])

def test_zip_enforces_uncompressed_and_compression_ratio_limits(tmp_path):
    bundle=zip_bundle([], {"payload.bin":bytes(range(256))*16})
    result=import_zip(bundle,storage_root=tmp_path/"unpacked",records_file=tmp_path/"unpacked.jsonl",
        uploader_id="ops",limits={"max_uncompressed_bytes":1024})
    assert "uncompressed size limit" in result["rejected_files"][0]["reason"]
    highly_compressed=zip_bundle([], {"payload.bin":b"x"*4096})
    result=import_zip(highly_compressed,storage_root=tmp_path/"ratio",records_file=tmp_path/"ratio.jsonl",
        uploader_id="ops",limits={"max_compression_ratio":2})
    assert any("compression ratio" in row["reason"] for row in result["rejected_files"])

def test_import_requires_metadata_rights_consent_and_valid_image(tmp_path):
    no_metadata=zip_bundle([],{"x.png":png_bytes()})
    report=import_zip(no_metadata,storage_root=tmp_path/"store",records_file=tmp_path/"records.jsonl",uploader_id="ops")
    assert report["missing_metadata"]==1 and report["successfully_imported"]==0
    citizen=metadata("citizen.png",source_type="citizen_complaint",source_organization="Citizen",
                     source_reference="complaint-ref",source_license="permission pending",
                     permission_reference="citizen-consent:1",intended_usage="training")
    report=import_zip(zip_bundle([citizen],{"citizen.png":png_bytes()}),storage_root=tmp_path/"store-citizen",
                      records_file=tmp_path/"records.jsonl",uploader_id="ops")
    assert report["successfully_imported"]==0 and "purpose-specific consent" in report["rejected_files"][0]["reason"]
    invalid=import_zip(zip_bundle([metadata("bad.png")],{"bad.png":b"not an image"}),
                       storage_root=tmp_path/"store",records_file=tmp_path/"records.jsonl",uploader_id="ops")
    assert invalid["invalid_image_files"]==1
    mismatch=import_zip(zip_bundle([metadata("wrong.jpg")],{"wrong.jpg":png_bytes()}),
        storage_root=tmp_path/"store2",records_file=tmp_path/"records2.jsonl",uploader_id="ops")
    assert any("extension does not match" in item["reason"] for item in mismatch["rejected_files"])

def test_csv_manifest_import_is_supported_and_unknown_references_are_rejected(tmp_path):
    row=metadata("water.png")
    import csv
    import io
    output=io.StringIO(); writer=csv.DictWriter(output,fieldnames=["dataset_version",*row.keys()]); writer.writeheader()
    writer.writerow({"dataset_version":"csv-v1",**row})
    archive=BytesIO()
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.csv",output.getvalue()); z.writestr("water.png",png_bytes())
    result=import_zip(archive.getvalue(),storage_root=tmp_path/"private",records_file=tmp_path/"records.jsonl",uploader_id="ops")
    assert result["successfully_imported"]==1
    bad=metadata("bad.png",source_reference="unknown")
    result=import_zip(zip_bundle([bad],{"bad.png":png_bytes()}),storage_root=tmp_path/"private2",records_file=tmp_path/"records2.jsonl",uploader_id="ops")
    assert result["missing_rights_information"]==1 and result["successfully_imported"]==0

def test_exact_duplicate_import_and_unknown_rights_are_not_released(tmp_path):
    img=png_bytes()
    result=import_zip(zip_bundle([metadata("a.png"),metadata("b.png")],{"a.png":img,"b.png":img}),
        storage_root=tmp_path/"private",records_file=tmp_path/"records.jsonl",uploader_id="ops")
    assert result["successfully_imported"]==1 and result["duplicate_images"]==1
    row=json.loads((tmp_path/"records.jsonl").read_text().splitlines()[0])
    rights=tmp_path/"rights.jsonl"
    with pytest.raises(ValueError,match="decision reason"): append_rights_decision(rights,image_id=row["image_id"],actor_id="reviewer",status="VERIFIED",reason="",reference="permit",records_file=tmp_path/"records.jsonl")
    assert effective_rights_status(rights,row["image_id"])=="PENDING_VERIFICATION"
    with pytest.raises(ValueError,match="private intake registry"):
        append_rights_decision(rights,image_id="missing",actor_id="reviewer",status="VERIFIED",reason="reviewed",reference="permit",records_file=tmp_path/"records.jsonl")

def test_near_duplicate_candidate_requires_human_resolution_before_release(tmp_path):
    first=png_bytes()
    original=Image.open(BytesIO(first))
    from PIL.PngImagePlugin import PngInfo
    info=PngInfo(); info.add_text("capture","another encoding")
    second=BytesIO(); original.save(second,format="PNG",pnginfo=info); second=second.getvalue()
    archive=zip_bundle([metadata("a.png"),metadata("b.png")],{"a.png":first,"b.png":second})
    result=import_zip(archive,storage_root=tmp_path/"private",records_file=tmp_path/"records.jsonl",uploader_id="ops")
    assert result["successfully_imported"]==2 and result["suspected_near_duplicates"]==1
    rows=[json.loads(line) for line in (tmp_path/"records.jsonl").read_text().splitlines()]
    candidate=next(row for row in rows if row.get("near_duplicate_of"))
    releases=release_manifest_records(tmp_path/"records.jsonl",tmp_path/"rights.jsonl",dataset_version="dept-v1")
    assert next(row for row in releases if row["image_id"]==candidate["image_id"])["near_duplicate_review_status"]=="PENDING"
    decision=append_near_duplicate_decision(tmp_path/"duplicate-review.jsonl",image_id=candidate["image_id"],
        reviewer_id="dataset-reviewer",decision="DISTINCT",reason="different capture; visible service state differs",
        records_file=tmp_path/"records.jsonl")
    assert decision["status"]=="RESOLVED"
    release=release_manifest_records(tmp_path/"records.jsonl",tmp_path/"rights.jsonl",
        duplicate_review_ledger=tmp_path/"duplicate-review.jsonl",dataset_version="dept-v1")
    assert next(row for row in release if row["image_id"]==candidate["image_id"])["near_duplicate_review_status"]=="RESOLVED"

def test_rights_revocation_is_append_only_and_excludes_future_release(tmp_path):
    result=import_zip(zip_bundle([metadata("a.png")],{"a.png":png_bytes()}),storage_root=tmp_path/"private",
       records_file=tmp_path/"records.jsonl",uploader_id="ops")
    row=json.loads((tmp_path/"records.jsonl").read_text().splitlines()[0])
    rights=tmp_path/"rights.jsonl"
    append_rights_decision(rights,image_id=row["image_id"],actor_id="rights-reviewer",status="VERIFIED",
        reason="department authorization checked",reference="resolution:12/2026",records_file=tmp_path/"records.jsonl")
    case=AnnotationCase(image_id=row["image_id"],dataset_version="dept-v1",assigned_annotator_id="annotator")
    case=submit_annotation(case,actor_id="annotator",category_id="LEAKAGE",notes="visible flow from joint")
    append_case_snapshot(tmp_path/"annotations.jsonl",case,intake_records=tmp_path/"records.jsonl")
    case=add_independent_review(case,actor_id="reviewer",category_id="LEAKAGE")
    append_case_snapshot(tmp_path/"annotations.jsonl",case,intake_records=tmp_path/"records.jsonl")
    released=release_manifest_records(tmp_path/"records.jsonl",rights,tmp_path/"annotations.jsonl",dataset_version="dept-v1")
    assert released[0]["usage_rights_status"]=="approved"
    assert released[0]["annotation_status"]=="approved" and released[0]["category_id"]=="LEAKAGE"
    append_rights_decision(rights,image_id=row["image_id"],actor_id="rights-reviewer",status="REVOKED",
        reason="authorization withdrawn",reference="withdrawal:4",records_file=tmp_path/"records.jsonl")
    assert effective_rights_status(rights,row["image_id"])=="REVOKED"
    assert release_manifest_records(tmp_path/"records.jsonl",rights,tmp_path/"annotations.jsonl",dataset_version="dept-v1")[0]["usage_rights_status"]=="pending"
    assert len(rights.read_text().splitlines())==2
    with pytest.raises(ValueError,match="invalid rights transition"):
        append_rights_decision(rights,image_id=row["image_id"],actor_id="reviewer",status="VERIFIED",
            reason="re-enable",reference="new",records_file=tmp_path/"records.jsonl")
    events=rights.read_text(encoding="utf-8").splitlines()
    first=json.loads(events[0]); first["reason"]="tampered"; events[0]=json.dumps(first)
    rights.write_text("\n".join(events)+"\n",encoding="utf-8")
    with pytest.raises(ValueError,match="integrity"):
        effective_rights_status(rights,row["image_id"])

def test_annotation_independent_review_disagreement_adjudication_and_reannotation():
    case=AnnotationCase(image_id="i1",dataset_version="v1",assigned_annotator_id="annotator-a")
    with pytest.raises(PermissionError):
        submit_annotation(case,actor_id="other",category_id="LEAKAGE")
    case=submit_annotation(case,actor_id="annotator-a",category_id="LEAKAGE",notes="visible spray")
    case=add_independent_review(case,actor_id="reviewer-b",category_id="UNCERTAIN",notes="source obscured")
    assert case.task_status=="ADJUDICATION_REQUIRED"
    with pytest.raises(PermissionError):
        adjudicate(case,reviewer_id="reviewer-b",final_category="LEAKAGE",rationale="same reviewer")
    case=adjudicate(case,reviewer_id="adjudicator-c",final_category="UNCERTAIN",rationale="source is not visually established")
    assert case.task_status=="VERIFIED" and len(case.submissions)==2 and len(case.history)==3
    case=request_reannotation(case,reviewer_id="adjudicator-d",reason="new image crop required")
    case=submit_annotation(case,actor_id="annotator-a",category_id="UNCERTAIN")
    assert len(case.submissions)==3 and len(case.history)==5
    report=annotation_quality_report([case])
    assert report["reviewer_disagreements"]==1 and report["uncertain_annotations"]==2
    rejected=reject_annotation(case,reviewer_id="reviewer-z",reason="image is not infrastructure")
    assert rejected.task_status=="REJECTED" and len(rejected.history)==6

def test_readiness_requires_rights_verified_labels_split_coverage_and_independent_groups():
    defaults=ReadinessThresholds(min_training_per_class=2,min_validation_groups_per_class=1,min_testing_groups_per_class=2)
    rows=[]
    for category in ("LEAKAGE","PIPE_DAMAGE"):
        for i in range(6):
            split="training" if i<2 else ("validation" if i==2 else "testing")
            rows.append({"image_id":f"{category}-{i}","category_id":category,"dataset_version":"v1",
                "permission_verification_status":"VERIFIED","source_verification_status":"VERIFIED","usage_rights_status":"approved","annotation_status":"VERIFIED","split":split,
                "group_id":f"{category}-g{i}","content_sha256":f"{i:064x}",
                "quality_assessment":{"is_usable":True}})
    report=assess_readiness(rows,categories=["LEAKAGE","PIPE_DAMAGE"],thresholds=defaults)
    assert report["status"]=="READY_FOR_BASELINE_TRAINING"
    assert all(item["status"]=="READY_FOR_BASELINE_TRAINING" for item in report["categories"].values())
    rows[0]["permission_verification_status"]="REVOKED"
    blocked=assess_readiness(rows,categories=["LEAKAGE"],thresholds=defaults)
    assert blocked["status"]=="BLOCKED" and any("rights" in reason for reason in blocked["reasons"])
    insufficient=assess_readiness([],categories=["LEAKAGE"],thresholds=defaults)
    assert insufficient["status"]=="NOT_READY" and "found 0" in " ".join(insufficient["reasons"])
    leakage_rows=[dict(row) for row in rows if row["category_id"]=="LEAKAGE"]
    leakage_rows[3]["group_id"]=leakage_rows[0]["group_id"]
    group_block=assess_readiness(leakage_rows,categories=["LEAKAGE"],thresholds=defaults)
    assert group_block["status"]=="BLOCKED" and any("leakage" in reason for reason in group_block["reasons"])

def test_training_is_blocked_before_loading_optional_framework_or_checkpoint(tmp_path):
    from ai.inspection.training import TrainingBlocked,TrainingConfig,train_baseline
    manifest=tmp_path/"empty-release.json"
    manifest.write_text(json.dumps({"dataset_version":"empty-v1","records":[]}))
    with pytest.raises(TrainingBlocked) as caught:
        train_baseline(manifest_path=manifest,images_root=tmp_path,output_root=tmp_path/"models",
            model_version="exp-1",pretrained_checkpoint=tmp_path/"not-downloaded.pt",
            pretrained_sha256="0"*64,pretrained_source="",pretrained_license="")
    assert caught.value.readiness["status"]=="NOT_READY"
    assert not (tmp_path/"models").exists()
    config=TrainingConfig(seed=41,epochs=2,batch_size=4)
    assert TrainingConfig(seed=41,epochs=2,batch_size=4)==config
    with pytest.raises(ValueError): TrainingConfig(epochs=31)

def test_held_out_evaluation_requires_registry_approval_before_opening_test_data():
    from ai.inspection.run_experiment import require_testing_approval
    with pytest.raises(PermissionError,match="prior APPROVED_FOR_TESTING"):
        require_testing_approval({"status":"TRAINED","approval_status":"NOT_APPROVED"})
    require_testing_approval({"status":"APPROVED_FOR_TESTING","approval_status":"APPROVED_FOR_TESTING"})

def test_offline_operator_policy_enforces_os_identity_role_and_organization(tmp_path,monkeypatch):
    from ai.inspection.dataset.operator_policy import resolve_assignee,resolve_current
    policy=tmp_path/"operators.json"
    policy.write_text(json.dumps({"operators":[
        {"os_account":"department-annotator","actor_id":"fw-1","role":"FIELD_WORKER","organizations":["Water Board A"],"active":True},
        {"os_account":"department-admin","actor_id":"admin-1","role":"DEPARTMENT_ADMIN","organizations":["Water Board A"],"active":True},
    ]}))
    monkeypatch.setattr("ai.inspection.dataset.operator_policy.getpass.getuser",lambda:"department-admin")
    assert resolve_current(policy,allowed_roles={"DEPARTMENT_ADMIN"},organization="Water Board A")["actor_id"]=="admin-1"
    with pytest.raises(PermissionError,match="source organization"):
        resolve_current(policy,allowed_roles={"DEPARTMENT_ADMIN"},organization="Water Board B")
    with pytest.raises(PermissionError,match="role"):
        resolve_current(policy,allowed_roles={"SUPER_ADMIN"})
    assert resolve_assignee(policy,actor_id="fw-1",organization="Water Board A")["role"]=="FIELD_WORKER"
    with pytest.raises(PermissionError,match="outside"):
        resolve_assignee(policy,actor_id="fw-1",organization="Water Board B")

