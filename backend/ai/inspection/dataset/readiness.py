"""Configurable evidence gates for category-specific baseline dataset readiness."""
from __future__ import annotations
from collections import Counter
from dataclasses import dataclass
from typing import Any
from ai.inspection.taxonomy import supported_category_ids

@dataclass(frozen=True)
class ReadinessThresholds:
    min_training_per_class: int = 100
    min_validation_groups_per_class: int = 10
    min_testing_groups_per_class: int = 20
    def __post_init__(self):
        if min(self.min_training_per_class,self.min_validation_groups_per_class,self.min_testing_groups_per_class)<1:
            raise ValueError("Readiness thresholds must be positive")

def assess_readiness(records: list[dict[str,Any]], *, categories: list[str]|None=None,
                     thresholds: ReadinessThresholds|None=None, model_status: str|None=None) -> dict[str,Any]:
    """Assess released manifest rows; never treats a status label as proof of good science."""
    from ai.inspection.taxonomy import BY_ID
    gates=thresholds or ReadinessThresholds()
    requested=categories or ["LEAKAGE"]
    if not requested or any(c not in BY_ID or c=="UNCERTAIN" for c in requested):
        raise ValueError("Readiness categories must be known damage classes; UNCERTAIN is not trainable")
    versions={row.get("dataset_version") for row in records}
    report={"dataset_version":next(iter(versions)) if len(versions)==1 else None,
        "thresholds":{"training_per_class":gates.min_training_per_class,
            "validation_independent_groups_per_class":gates.min_validation_groups_per_class,
            "testing_independent_groups_per_class":gates.min_testing_groups_per_class},
        "categories":{},"status":"NOT_READY","reasons":[]}
    if len(versions)>1: report["reasons"].append("records contain mixed dataset versions")
    group_splits={}; hash_splits={}; phash_rows=[]
    for row in records:
        group=str(row.get("group_id") or row.get("event_id") or row.get("image_id"))
        if row.get("split") in {"training","validation","testing"}: group_splits.setdefault(group,set()).add(row["split"])
        digest=row.get("content_sha256")
        if digest and row.get("split") in {"training","validation","testing"}: hash_splits.setdefault(str(digest),set()).add(row["split"])
        phash=row.get("perceptual_hash")
        if phash:
            try: phash_rows.append((int(str(phash),16),row.get("split"),row.get("image_id")))
            except ValueError: pass
    near_leak_ids=set(); bands={}; band_count=5; width=13
    for bits,split,image_id in phash_rows:
        if split not in {"training","validation","testing"}: continue
        bit_string=f"{bits:064b}"; candidates=set(); start=0
        for band in range(band_count):
            segment=bit_string[start:start+width]; start+=width
            candidates.update(bands.get((band,segment),()))
        for previous_bits,previous_split,previous_id in candidates:
            if split!=previous_split and (bits^previous_bits).bit_count()<=4:
                near_leak_ids.update({image_id,previous_id})
        start=0
        for band in range(band_count):
            segment=bit_string[start:start+width]; start+=width
            bands.setdefault((band,segment),[]).append((bits,split,image_id))
    for category in requested:
        selected=[r for r in records if r.get("category_id")==category]
        eligible=[]; blockers=[]
        for row in selected:
            row_blockers=[]
            rights_state=row.get("permission_verification_status",row.get("rights_status"))
            rights_ok=(rights_state=="VERIFIED" and row.get("usage_rights_status")=="approved") if rights_state is not None else row.get("usage_rights_status")=="approved"
            if row.get("source_verification_status") is not None: rights_ok=rights_ok and row.get("source_verification_status")=="VERIFIED"
            if not rights_ok: row_blockers.append("image lacks verified rights")
            if row.get("annotation_status") not in {"VERIFIED","verified","approved"}: row_blockers.append("annotation is not independently verified")
            if rights_state in {"REJECTED","EXPIRED","REVOKED"}: row_blockers.append("image rights are rejected, expired, or revoked")
            if row.get("duplicate_leakage") or row.get("group_leakage"): row_blockers.append("duplicate or related-group leakage is unresolved")
            if row.get("near_duplicate_of") and not (row.get("near_duplicate_review_status")=="RESOLVED" and row.get("near_duplicate_review_reason")):
                row_blockers.append("suspected near duplicate awaits human review")
            group=str(row.get("group_id") or row.get("event_id") or row.get("image_id"))
            if len(group_splits.get(group,set()))>1 or row.get("image_id") in near_leak_ids: row_blockers.append("duplicate or related-group leakage crosses dataset splits")
            if row.get("content_sha256") and len(hash_splits.get(str(row["content_sha256"]),set()))>1: row_blockers.append("exact duplicate content crosses dataset splits")
            quality=row.get("quality_assessment") or {}
            if row.get("image_quality_usable") is False or quality.get("is_usable") is False: row_blockers.append("image failed image-quality review")
            if row.get("split") not in {"training","validation","testing"}: row_blockers.append("split metadata is missing or invalid")
            if row_blockers: blockers.extend(row_blockers)
            else: eligible.append(row)
        split_counts=Counter(r.get("split") for r in eligible)
        def independent(split):
            return len({str(r.get("group_id") or r.get("event_id") or r.get("image_id")) for r in eligible if r.get("split")==split})
        missing=[]
        if split_counts["training"]<gates.min_training_per_class: missing.append(f"training requires {gates.min_training_per_class} verified {category} examples; found {split_counts['training']}")
        if independent("validation")<gates.min_validation_groups_per_class: missing.append(f"validation requires {gates.min_validation_groups_per_class} independent groups; found {independent('validation')}")
        if independent("testing")<gates.min_testing_groups_per_class: missing.append(f"testing requires {gates.min_testing_groups_per_class} independent groups; found {independent('testing')}")
        status="BLOCKED" if blockers else ("READY_FOR_EVALUATION" if model_status=="TRAINED" and not missing else ("READY_FOR_BASELINE_TRAINING" if not missing else "NOT_READY"))
        report["categories"][category]={"status":status,"total_records":len(selected),
            "verified_training_examples":split_counts["training"],
            "verified_validation_independent_groups":independent("validation"),
            "verified_testing_independent_groups":independent("testing"),
            "reasons":list(dict.fromkeys(blockers+missing)),
            "class_distribution":dict(Counter(r.get("category_id") for r in selected))}
    states=[v["status"] for v in report["categories"].values()]
    if "BLOCKED" in states: report["status"]="BLOCKED"
    elif model_status=="TRAINED" and any(s=="READY_FOR_EVALUATION" for s in states): report["status"]="READY_FOR_EVALUATION"
    elif any(s=="READY_FOR_BASELINE_TRAINING" for s in states): report["status"]="READY_FOR_BASELINE_TRAINING"
    else: report["status"]="NOT_READY"
    report["reasons"]=list(dict.fromkeys(report["reasons"]+[reason for cat in report["categories"].values() for reason in cat["reasons"]]))
    report["meets_thresholds_is_not_a_performance_or_safety_guarantee"]=True
    return report

