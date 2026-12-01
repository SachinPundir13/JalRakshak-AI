"""Offline dataset governance, annotation workflow and reproducible group splits."""
from __future__ import annotations
import hashlib, json, re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator
from ai.inspection.preprocessing.image_quality import assess_image_quality
from ai.inspection.taxonomy import BY_ID
STATUSES = {"PENDING", "IN_PROGRESS", "ANNOTATED", "VERIFIED", "REJECTED"}
SPLITS = ("training", "validation", "testing")
SUPPORTED = {".jpg", ".jpeg", ".png", ".webp"}

class AnnotationEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    actor_id: str = Field(min_length=1, max_length=128)
    timestamp: datetime
    category_id: str | None = None
    notes: str | None = Field(default=None, max_length=2000)
    @field_validator("status")
    @classmethod
    def valid_status(cls, value):
        if value not in STATUSES: raise ValueError("Unsupported annotation status")
        return value
    @field_validator("category_id")
    @classmethod
    def valid_category(cls, value):
        if value is not None and value not in BY_ID: raise ValueError("Unknown taxonomy category")
        return value

class AnnotationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image_id: str = Field(min_length=1, max_length=128)
    dataset_version: str = Field(min_length=1, max_length=64)
    status: str = "PENDING"
    category_id: str | None = None
    annotator_id: str | None = None
    annotated_at: datetime | None = None
    reviewer_id: str | None = None
    reviewed_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)
    history: list[AnnotationEvent] = Field(default_factory=list)
    @field_validator("status")
    @classmethod
    def valid_status(cls, value):
        if value not in STATUSES: raise ValueError("Unsupported annotation status")
        return value
    @field_validator("category_id")
    @classmethod
    def valid_category(cls, value):
        if value is not None and value not in BY_ID: raise ValueError("Unknown taxonomy category")
        return value

def transition_annotation(record: AnnotationRecord, *, status: str, actor_id: str,
                          category_id: str | None = None, notes: str | None = None,
                          at: datetime | None = None) -> AnnotationRecord:
    """Append a status event; verification requires an independent reviewer."""
    now = at or datetime.now(timezone.utc)
    event = AnnotationEvent(status=status, actor_id=actor_id, timestamp=now, category_id=category_id, notes=notes)
    allowed = {"PENDING":{"IN_PROGRESS","REJECTED"}, "IN_PROGRESS":{"ANNOTATED","REJECTED"},
               "ANNOTATED":{"VERIFIED","IN_PROGRESS","REJECTED"}, "VERIFIED":{"IN_PROGRESS","REJECTED"},
               "REJECTED":{"IN_PROGRESS"}}
    if status not in allowed[record.status]: raise ValueError(f"Invalid annotation transition: {record.status} -> {status}")
    if status == "ANNOTATED" and category_id is None: raise ValueError("Annotated records require a category; use UNCERTAIN when ambiguous")
    if status == "VERIFIED":
        if record.status != "ANNOTATED" or record.category_id is None: raise ValueError("Only categorized annotations can be verified")
        if actor_id == record.annotator_id: raise ValueError("Reviewer must differ from annotator")
        if category_id is not None and category_id != record.category_id: raise ValueError("Resolve reviewer disagreement before verification")
    return record.model_copy(update={
        "status":status, "category_id":category_id if status == "ANNOTATED" else record.category_id,
        "annotator_id":actor_id if status == "ANNOTATED" else record.annotator_id,
        "annotated_at":now if status == "ANNOTATED" else record.annotated_at,
        "reviewer_id":actor_id if status == "VERIFIED" else record.reviewer_id,
        "reviewed_at":now if status == "VERIFIED" else record.reviewed_at,
        "notes":notes if notes is not None else record.notes, "history":[*record.history,event]})

def governance_report(records: list[dict[str, Any]]) -> dict[str, Any]:
    result = {"total_images":len(records),"approved_images":0,"rejected_images":0,"awaiting_review":0,
              "missing_rights":0,"invalid_labels":0,"excluded_duplicates":0,"excluded_reasons":Counter()}
    for row in records:
        status = str(row.get("annotation_status", row.get("status","pending"))).upper()
        rights = row.get("usage_rights_status") == "approved" and str(row.get("source_license","")).casefold() not in {"","unknown","unverified","none"} and str(row.get("source_permission_reference","")).casefold() not in {"","unknown","unverified","none"}
        consent = row.get("image_source") != "citizen_complaint" or (row.get("consent_status") == "documented" and bool(row.get("consent_reference")))
        if not rights or not consent: result["missing_rights"] += 1
        if row.get("category_id") not in BY_ID: result["invalid_labels"] += 1
        if status == "REJECTED":
            result["rejected_images"] += 1
            result["excluded_reasons"][row.get("exclusion_reason") or "rejected without reason"] += 1
        elif status not in {"APPROVED","VERIFIED"}: result["awaiting_review"] += 1
        elif rights and consent and row.get("category_id") in BY_ID and not row.get("exclusion_reason"): result["approved_images"] += 1
        if row.get("duplicate_of"):
            result["excluded_duplicates"] += 1
            result["excluded_reasons"][row.get("exclusion_reason") or "duplicate"] += 1
    result["excluded_reasons"] = dict(result["excluded_reasons"])
    return result

def _safe_path(root: Path, value: str) -> Path:
    path = PurePosixPath(value.replace("\\","/"))
    if path.is_absolute() or ".." in path.parts: raise ValueError("Unsafe image path")
    base = root.resolve(); resolved = (base / Path(*path.parts)).resolve()
    if resolved != base and base not in resolved.parents: raise ValueError("Image path escapes dataset root")
    return resolved

def _phash(data: bytes) -> str:
    import cv2, numpy as np
    image = cv2.imdecode(np.frombuffer(data,dtype=np.uint8),cv2.IMREAD_GRAYSCALE)
    if image is None: raise ValueError("corrupt image")
    low = cv2.dct(cv2.resize(image,(32,32)).astype(np.float32))[:8,:8]
    median = float(np.median(low[1:,1:]))
    value = 0
    for bit in (low.flatten() > median): value = (value << 1) | int(bit)
    return f"{value:016x}"

def prepare_dataset(manifest: dict[str,Any], dataset_root: str|Path, *, seed: int=2026,
                    split_ratios: dict[str,float]|None=None, near_duplicate_distance: int=4) -> dict[str,Any]:
    """Validate rights/labels/files, report exclusions and assign whole groups reproducibly."""
    from io import BytesIO
    from PIL import Image
    root=Path(dataset_root); version=manifest.get("dataset_version")
    if not isinstance(version,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}",version):
        raise ValueError("dataset_version must be a safe immutable version identifier")
    ratios=split_ratios or {"training":.70,"validation":.15,"testing":.15}
    if set(ratios)!=set(SPLITS) or any(v<=0 for v in ratios.values()) or abs(sum(ratios.values())-1)>1e-8: raise ValueError("Split ratios must be positive and sum to one")
    good=[]; rejected=[]; manual=[]; exact={}; phashes=[]
    for raw in manifest.get("records",[]):
        row=dict(raw); reasons=[]
        try:
            path=_safe_path(root,str(row.get("image_path","")))
            if any(part.casefold() in {"complaint","complaints","uploads"} for part in PurePosixPath(str(row.get("image_path","")).replace("\\","/")).parts):
                reasons.append("private complaint upload paths are not permitted in dataset manifests")
            if path.suffix.casefold() not in SUPPORTED: raise ValueError("unsupported image format")
            data=path.read_bytes(); sha=hashlib.sha256(data).hexdigest()
            if row.get("content_sha256") and row["content_sha256"].lower()!=sha: reasons.append("SHA-256 mismatch")
            row["content_sha256"]=sha
            with Image.open(BytesIO(data)) as im: im.verify()
            with Image.open(BytesIO(data)) as im: w,h,fmt=im.width,im.height,im.format
            row["image_width"],row["image_height"]=w,h
            if fmt not in {"JPEG","PNG","WEBP"}: reasons.append("unsupported decoded format")
            if min(w,h)<32: reasons.append("dimensions below 32x32")
            quality=assess_image_quality(data); row["quality_assessment"]=quality.as_dict()
            if quality.is_usable is not True: manual.append({"image_id":row.get("image_id"),"warnings":quality.warnings})
            ph=_phash(data)
            if row.get("perceptual_hash") and row["perceptual_hash"].lower()!=ph: reasons.append("perceptual hash mismatch")
            row["perceptual_hash"]=ph
            if sha in exact:
                row["duplicate_of"]=exact[sha]; reasons.append("exact duplicate")
            else: exact[sha]=str(row.get("image_id"))
            bits=int(ph,16)
            related_group = None
            for previous,prev_id,prev_group in phashes:
                if (bits^previous).bit_count()<=near_duplicate_distance:
                    row["near_duplicate_of"]=prev_id
                    related_group=prev_group
                    resolved=(row.get("near_duplicate_review_status")=="RESOLVED" and bool(row.get("near_duplicate_review_reason")))
                    if not resolved:
                        row["near_duplicate_review_status"]="PENDING"
                        manual.append({"image_id":row.get("image_id"),"warnings":[f"suspected near duplicate of {prev_id}"]})
                    break
            explicit_group=str(row.get("group_id") or row.get("event_id") or row.get("capture_group_id") or f"image:{row['image_id']}")
            if related_group is not None: row["_near_group"]=related_group
            phashes.append((bits,str(row.get("image_id")),related_group or explicit_group))
            if row.get("usage_rights_status")!="approved" or str(row.get("source_license","")).casefold() in {"","unknown","unverified","none"} or str(row.get("source_permission_reference","")).casefold() in {"","unknown","unverified","none"}: reasons.append("missing or unapproved rights")
            if row.get("image_source")=="citizen_complaint" and (row.get("consent_status")!="documented" or not row.get("consent_reference")): reasons.append("missing purpose-specific citizen consent")
            if row.get("annotation_status") not in {"verified","VERIFIED","approved"}: reasons.append("annotation not verified")
            if row.get("category_id") not in BY_ID: reasons.append("invalid category")
            if row.get("category_id")=="UNCERTAIN": reasons.append("UNCERTAIN excluded from classifier dataset")
            if row.get("exclusion_reason"): reasons.append(str(row["exclusion_reason"]))
            if reasons: row["exclusion_reason"]="; ".join(dict.fromkeys(reasons)); rejected.append(row)
            else: row["annotation_status"]="approved"; good.append(row)
        except Exception as exc:
            row["exclusion_reason"]=f"validation failed: {type(exc).__name__}"; rejected.append(row)
    groups=defaultdict(list)
    for row in good:
        group=str(row.get("_near_group") or row.get("group_id") or row.get("event_id") or row.get("capture_group_id") or f"image:{row['image_id']}")
        groups[group].append(row)
    total=len(good); targets={k:total*ratios[k] for k in SPLITS}; counts=Counter(); assigned={}
    for group in sorted(groups,key=lambda g:hashlib.sha256(f"{seed}:{g}".encode()).hexdigest()):
        size=len(groups[group])
        split=min(SPLITS,key=lambda k:((counts[k]+size-targets[k])**2-(counts[k]-targets[k])**2,SPLITS.index(k)))
        assigned[group]=split; counts[split]+=size
    for group, rows in groups.items():
        for row in rows: row["split"]=assigned[group]; row["dataset_version"]=version
    group_splits=defaultdict(set)
    for row in good:
        group=str(row.get("_near_group") or row.get("group_id") or row.get("event_id") or row.get("capture_group_id") or f"image:{row['image_id']}")
        group_splits[group].add(row["split"])
    leakage_warnings=sorted(group for group,splits in group_splits.items() if len(splits)>1)
    # Re-run the Phase 3A release validator against the produced split assignment.
    from ai.inspection.dataset.validation import validate_manifest
    release_records=[]
    for row in good:
        release_records.append({key:row.get(key) for key in (
            "image_id","split","image_path","category_id","annotation_status","annotator_id",
            "annotation_timestamp","image_source","source_license","source_permission_reference",
            "consent_status","consent_reference","usage_rights_status","dataset_version",
            "notes","content_sha256","perceptual_hash","group_id","exclusion_reason")})
    validate_manifest({"dataset_version":version,"records":release_records},near_duplicate_distance=near_duplicate_distance)
    class_dist=dict(Counter(row["category_id"] for row in good))
    return {"dataset_version":version,"seed":seed,"split_ratios":ratios,"total_images":len(manifest.get("records",[])),
        "eligible_images":len(good),"rejected_images":len(rejected),
        "exact_duplicates":sum("exact duplicate" in r.get("exclusion_reason","") for r in rejected),
        "suspected_near_duplicates":sum(any("near duplicate" in w for w in x["warnings"]) for x in manual),
        "class_distribution":class_dist,"split_distribution":{s:sum(r["split"]==s for r in good) for s in SPLITS},
        "split_class_distribution":{s:dict(Counter(r["category_id"] for r in good if r["split"]==s)) for s in SPLITS},
        "potential_leakage_warnings":leakage_warnings,"images_requiring_manual_review":manual,
        "rejected":[{"image_id":r.get("image_id"),"reason":r["exclusion_reason"]} for r in rejected],"records":good}

def write_preparation_outputs(result: dict[str,Any], output_dir: str|Path) -> None:
    """Write versioned report and split JSONL files; fail instead of overwrite."""
    version=result.get("dataset_version")
    if not isinstance(version,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}",version):
        raise ValueError("dataset_version must be a safe immutable version identifier")
    root=Path(output_dir).resolve()
    target=(root/version).resolve()
    if root not in target.parents: raise ValueError("dataset release output escaped its configured root")
    if target.exists(): raise FileExistsError("Dataset version output already exists")
    target.mkdir(parents=True)
    try:
        safe={k:v for k,v in result.items() if k!="records"}
        (target/"report.json").write_text(json.dumps(safe,indent=2,sort_keys=True),encoding="utf-8")
        release_records=[]
        for split in SPLITS:
            rows=[r for r in result["records"] if r["split"]==split]
            (target/f"{split}.jsonl").write_text("".join(json.dumps(r,sort_keys=True)+"\n" for r in rows),encoding="utf-8")
            release_records.extend(rows)
        # The training/readiness tools consume one validated, versioned release.
        # Keep it alongside split JSONL exports so no caller has to reconstruct it.
        release_records.sort(key=lambda row:(SPLITS.index(row["split"]),str(row["image_id"])))
        (target/"manifest.json").write_text(json.dumps({"dataset_version":result["dataset_version"],
            "records":release_records},indent=2,sort_keys=True),encoding="utf-8")
    except Exception:
        import shutil
        shutil.rmtree(target,ignore_errors=True)
        raise

