"""Offline held-out evaluation utilities; no model training or inference activation."""
from __future__ import annotations
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Sequence
from ai.inspection.taxonomy import BY_ID

def classification_report(*, y_true: Sequence[str], y_pred: Sequence[str], labels: Sequence[str],
                          dataset_version: str, model_id: str, model_version: str,
                          inference_ms: Sequence[float] = (), model_size_bytes: int | None = None,
                          evaluated_at: datetime | None = None, split: str = "testing",
                          records: Sequence[dict[str,Any]] | None = None) -> dict[str,Any]:
    """Compute conventional classification metrics from verified held-out records only."""
    if split != "testing": raise ValueError("Evaluation metrics must use the held-out testing split")
    if len(y_true) != len(y_pred): raise ValueError("y_true and y_pred lengths differ")
    if records is not None:
        if len(records)!=len(y_true) or any(r.get("split")!="testing" for r in records): raise ValueError("Every evaluated record must belong to testing split")
        if any(r.get("annotation_status") not in {"verified","VERIFIED","approved"} for r in records): raise ValueError("Evaluation requires verified annotations")
        if any(r.get("dataset_version")!=dataset_version for r in records): raise ValueError("Evaluation records must match dataset version")
    names=list(labels)
    if len(set(names))!=len(names) or any(name not in BY_ID or name=="UNCERTAIN" for name in names): raise ValueError("Labels must be unique known classification categories excluding UNCERTAIN")
    if any(x not in names for x in [*y_true,*y_pred]): raise ValueError("Observed labels must be declared in labels")
    matrix=[[0 for _ in names] for _ in names]; support=Counter(y_true)
    index={label:i for i,label in enumerate(names)}
    for truth,pred in zip(y_true,y_pred): matrix[index[truth]][index[pred]]+=1
    per={}
    for label in names:
        tp=matrix[index[label]][index[label]]
        fp=sum(matrix[i][index[label]] for i in range(len(names)) if i!=index[label])
        fn=sum(matrix[index[label]][j] for j in range(len(names)) if j!=index[label])
        precision=tp/(tp+fp) if tp+fp else None
        recall=tp/(tp+fn) if tp+fn else None
        f1=(2*precision*recall/(precision+recall)) if precision is not None and recall is not None and precision+recall else (0.0 if precision==0 or recall==0 else None)
        per[label]={"precision":precision,"recall":recall,"f1":f1,"support":support[label],"false_positives":fp,"false_negatives":fn}
    def average(key, weighted):
        vals=[(m[key],m["support"]) for m in per.values() if m[key] is not None]
        if not vals:return None
        return sum(v*(s if weighted else 1) for v,s in vals)/sum(s if weighted else 1 for v,s in vals)
    present=[m for m in per.values() if m["support"]>0]
    imbalance={"class_support":dict(support),"max_to_min_present_class_ratio":(max(m["support"] for m in present)/min(m["support"] for m in present)) if present else None,
               "missing_classes":[l for l in names if support[l]==0]}
    accuracy=(sum(matrix[i][i] for i in range(len(names)))/len(y_true)) if y_true else None
    return {"dataset_version":dataset_version,"model_id":model_id,"model_version":model_version,
        "split":"testing","evaluation_timestamp":(evaluated_at or datetime.now(timezone.utc)).isoformat(),
        "accuracy":accuracy,
        "sample_count":len(y_true),"labels":names,"per_class":per,
        "macro":{"precision":average("precision",False),"recall":average("recall",False),"f1":average("f1",False)},
        "weighted":{"precision":average("precision",True),"recall":average("recall",True),"f1":average("f1",True)},
        "confusion_matrix":{"labels":names,"values":matrix},"class_imbalance":imbalance,
        "inference_latency_ms":{"sample_count":len(inference_ms),"mean":sum(inference_ms)/len(inference_ms) if inference_ms else None,
                                "p50":sorted(inference_ms)[len(inference_ms)//2] if inference_ms else None},
        "model_size_bytes":model_size_bytes,"false_positive_examples_unavailable":True,
        "false_negative_examples_unavailable":True,
        "unavailable_metrics":["calibration","confidence intervals","false-positive/false-negative image review","detection AP/mAP: no box annotations","segmentation IoU/Dice: no masks"]}

def recommend_task(category_id: str, *, annotations: Sequence[str] = ()) -> dict[str,str]:
    if category_id not in BY_ID: raise ValueError("Unknown taxonomy category")
    if category_id=="UNCERTAIN": return {"task":"human_review","rationale":"UNCERTAIN is an abstention/review outcome, not a damage class."}
    if any(a in {"bbox","box","bounding_box"} for a in annotations):
        return {"task":"object_detection","rationale":"Object-level localization annotations are present; validate detection metrics and annotation consistency."}
    if any(a in {"mask","segmentation"} for a in annotations):
        return {"task":"segmentation","rationale":"Pixel masks are present; evaluate IoU and Dice on held-out images."}
    if category_id in {"LEAKAGE","WATERLOGGING","TANK_OVERFLOW"}:
        return {"task":"specialist_candidate","rationale":"Scene context and visible fluid can be ambiguous; compare classification with localization or temporal/specialist approaches after data review."}
    return {"task":"image_classification","rationale":"Image-level category labels support a lightweight classification baseline; this recommendation is not an accuracy claim."}

