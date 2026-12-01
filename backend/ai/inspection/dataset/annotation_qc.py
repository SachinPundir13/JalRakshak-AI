"""Append-only annotation review and disagreement/adjudication helpers."""
from __future__ import annotations
import json, uuid
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field
from ai.inspection.taxonomy import BY_ID

class AnnotationSubmission(BaseModel):
    annotation_id: str = Field(default_factory=lambda:str(uuid.uuid4()))
    image_id: str
    annotator_id: str
    category_id: str
    notes: str|None = None
    status: str = "ANNOTATED"
    submitted_at: datetime = Field(default_factory=lambda:datetime.now(timezone.utc))
    @classmethod
    def create(cls, *, image_id: str, annotator_id: str, category_id: str, notes: str|None=None):
        if category_id not in BY_ID: raise ValueError("invalid taxonomy category")
        if not image_id.strip() or not annotator_id.strip(): raise ValueError("image and annotator are required")
        return cls(image_id=image_id,annotator_id=annotator_id,category_id=category_id,notes=notes)

class AnnotationCase(BaseModel):
    image_id: str
    dataset_version: str
    assigned_annotator_id: str
    assigned_by_id: str|None = None
    image_sha256: str|None = None
    task_status: str = "PENDING"
    created_at: datetime = Field(default_factory=lambda:datetime.now(timezone.utc))
    submissions: list[AnnotationSubmission] = Field(default_factory=list)
    history: list[dict[str,Any]] = Field(default_factory=list)
    adjudication: dict[str,Any]|None = None

def create_annotation_case(record: dict[str,Any], *, storage_root: str|Path,
                           assigned_annotator_id: str, assigned_by_id: str,
                           at: datetime|None=None) -> AnnotationCase:
    """Create an annotation task only for a revalidated private intake image."""
    from PIL import Image,UnidentifiedImageError
    from pathlib import PurePosixPath,PureWindowsPath
    key=str(record.get("storage_key","")); relative=PurePosixPath(key.replace("\\","/"))
    if relative.is_absolute() or PureWindowsPath(key).drive or ".." in relative.parts: raise ValueError("Unsafe private image reference")
    root=Path(storage_root).resolve(); image=(root/Path(*relative.parts)).resolve()
    if root not in image.parents or not image.is_file(): raise ValueError("Private intake image is unavailable")
    content=image.read_bytes(); digest=hashlib.sha256(content).hexdigest()
    if digest!=record.get("content_sha256"): raise ValueError("Image changed since intake validation")
    try:
        with Image.open(image) as decoded:
            decoded.verify()
        with Image.open(image) as decoded:
            if decoded.width<32 or decoded.height<32: raise ValueError("Image is invalid for annotation")
    except (OSError,UnidentifiedImageError):
        raise ValueError("Image failed decode validation and cannot be annotated") from None
    if not assigned_annotator_id.strip() or not assigned_by_id.strip(): raise ValueError("Annotator and assigning officer identities are required")
    timestamp=at or datetime.now(timezone.utc)
    event={"event":"TASK_ASSIGNED","actor_id":assigned_by_id,"assignee_id":assigned_annotator_id,"timestamp":timestamp.isoformat()}
    return AnnotationCase(image_id=record["image_id"],dataset_version=record["dataset_version"],
        assigned_annotator_id=assigned_annotator_id,assigned_by_id=assigned_by_id,
        image_sha256=digest,created_at=timestamp,history=[event])

def read_assigned_image(case: AnnotationCase, *, actor_id: str,
                        intake_records: str|Path, storage_root: str|Path) -> bytes:
    """Read image bytes only for the task's assigned operator in the controlled offline workspace."""
    if actor_id!=case.assigned_annotator_id: raise PermissionError("image is assigned to another annotator")
    records_path=Path(intake_records)
    if not records_path.is_file(): raise ValueError("private intake registry is unavailable")
    record=next((json.loads(line) for line in records_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and json.loads(line).get("image_id")==case.image_id),None)
    if record is None: raise ValueError("annotation image is not in private intake")
    from pathlib import PurePosixPath,PureWindowsPath
    key=record["storage_key"]; relative=PurePosixPath(key.replace("\\","/"))
    if relative.is_absolute() or PureWindowsPath(key).drive or ".." in relative.parts: raise ValueError("Unsafe private image reference")
    root=Path(storage_root).resolve(); image=(root/Path(*relative.parts)).resolve()
    if root not in image.parents or not image.is_file(): raise ValueError("Private intake image is unavailable")
    content=image.read_bytes()
    if hashlib.sha256(content).hexdigest()!=case.image_sha256: raise ValueError("Image changed after task assignment")
    return content

def submit_annotation(case: AnnotationCase, *, actor_id: str, category_id: str,
                      notes: str|None=None, at: datetime|None=None) -> AnnotationCase:
    if actor_id!=case.assigned_annotator_id: raise PermissionError("annotation task is assigned to a different annotator")
    if case.task_status not in {"PENDING","IN_PROGRESS","ANNOTATED","REANNOTATION_REQUESTED"}: raise ValueError("annotation task is not open")
    if any(s.annotator_id==actor_id for s in case.submissions) and case.task_status!="REANNOTATION_REQUESTED": raise ValueError("annotators submit once; corrections require an appended re-annotation request")
    submission=AnnotationSubmission.create(image_id=case.image_id,annotator_id=actor_id,category_id=category_id,notes=notes)
    timestamp=at or datetime.now(timezone.utc)
    history=[*case.history,{"event":"ANNOTATION_SUBMITTED","actor_id":actor_id,"category_id":category_id,"timestamp":timestamp.isoformat(),"notes":notes}]
    return case.model_copy(update={"task_status":"ANNOTATED","submissions":[*case.submissions,submission],"history":history})

def add_independent_review(case: AnnotationCase, *, actor_id: str, category_id: str,
                           notes: str|None=None, at: datetime|None=None) -> AnnotationCase:
    if not case.submissions: raise ValueError("review requires an existing annotation")
    if actor_id==case.assigned_annotator_id or any(s.annotator_id==actor_id for s in case.submissions):
        raise PermissionError("reviewer must be independent of all annotators")
    if category_id not in BY_ID: raise ValueError("invalid taxonomy category")
    if any(s.annotator_id==actor_id for s in case.submissions): raise ValueError("review already recorded")
    timestamp=at or datetime.now(timezone.utc)
    submission=AnnotationSubmission.create(image_id=case.image_id,annotator_id=actor_id,category_id=category_id,notes=notes)
    disagreement=any(s.category_id!=category_id for s in case.submissions)
    event={"event":"INDEPENDENT_REVIEW","actor_id":actor_id,"category_id":category_id,"timestamp":timestamp.isoformat(),"notes":notes}
    status="ADJUDICATION_REQUIRED" if disagreement else "VERIFIED"
    return case.model_copy(update={"task_status":status,"submissions":[*case.submissions,submission],
        "history":[*case.history,event]})

def adjudicate(case: AnnotationCase, *, reviewer_id: str, final_category: str,
               rationale: str, at: datetime|None=None) -> AnnotationCase:
    if case.task_status!="ADJUDICATION_REQUIRED": raise ValueError("case has no reviewer disagreement to adjudicate")
    if reviewer_id==case.assigned_annotator_id or any(s.annotator_id==reviewer_id for s in case.submissions):
        raise PermissionError("adjudicator must be independent of the annotators")
    if final_category not in BY_ID or not rationale.strip(): raise ValueError("valid final category and written rationale are required")
    timestamp=at or datetime.now(timezone.utc)
    decision={"reviewer_id":reviewer_id,"category_id":final_category,"rationale":rationale,"timestamp":timestamp.isoformat()}
    event={"event":"ADJUDICATED","actor_id":reviewer_id,"category_id":final_category,"timestamp":timestamp.isoformat(),"rationale":rationale}
    return case.model_copy(update={"task_status":"VERIFIED","adjudication":decision,"history":[*case.history,event]})

def request_reannotation(case: AnnotationCase, *, reviewer_id: str, reason: str,
                         at: datetime|None=None) -> AnnotationCase:
    if not case.submissions or not reason.strip(): raise ValueError("re-annotation requires existing work and a reason")
    if reviewer_id==case.assigned_annotator_id or any(s.annotator_id==reviewer_id for s in case.submissions):
        raise PermissionError("re-annotation reviewer must be independent of annotators")
    if case.task_status not in {"ANNOTATED","VERIFIED","ADJUDICATION_REQUIRED"}: raise ValueError("case is not eligible for re-annotation")
    timestamp=at or datetime.now(timezone.utc)
    event={"event":"REANNOTATION_REQUESTED","actor_id":reviewer_id,"timestamp":timestamp.isoformat(),"reason":reason}
    return case.model_copy(update={"task_status":"REANNOTATION_REQUESTED","history":[*case.history,event]})

def reject_annotation(case: AnnotationCase, *, reviewer_id: str, reason: str,
                      at: datetime|None=None) -> AnnotationCase:
    if not case.submissions or not reason.strip(): raise ValueError("rejection requires existing work and a reason")
    if reviewer_id==case.assigned_annotator_id or any(s.annotator_id==reviewer_id for s in case.submissions):
        raise PermissionError("reviewer must be independent of annotators")
    timestamp=at or datetime.now(timezone.utc)
    event={"event":"ANNOTATION_REJECTED","actor_id":reviewer_id,"timestamp":timestamp.isoformat(),"reason":reason}
    return case.model_copy(update={"task_status":"REJECTED","history":[*case.history,event]})

def annotation_quality_report(cases: list[AnnotationCase]) -> dict[str,Any]:
    from collections import Counter
    counts=Counter(case.task_status for case in cases); categories=Counter(); durations=[]
    disagreements=0; disagreement_details=[]
    for case in cases:
        labels={entry.category_id for entry in case.submissions}
        categories.update(entry.category_id for entry in case.submissions)
        if len(labels)>1:
            disagreements+=1
            disagreement_details.append({"image_id":case.image_id,"categories":sorted(labels),"status":case.task_status})
        if case.task_status=="VERIFIED":
            end=case.adjudication.get("timestamp") if case.adjudication else next((event["timestamp"] for event in reversed(case.history) if event["event"] in {"INDEPENDENT_REVIEW","ADJUDICATED"}),None)
            if end:
                try: durations.append((datetime.fromisoformat(end)-case.created_at).total_seconds())
                except (ValueError,TypeError): pass
    return {"task_count":len(cases),"pending":counts["PENDING"],"in_progress":counts["IN_PROGRESS"],
        "completed":counts["ANNOTATED"]+counts["ADJUDICATION_REQUIRED"]+counts["VERIFIED"],
        "verified":counts["VERIFIED"],"rejected":counts["REJECTED"],
        "uncertain_annotations":categories["UNCERTAIN"],"reviewer_disagreements":disagreements,
        "category_disagreements":disagreement_details,
        "category_submission_counts":dict(categories),
        "average_completion_seconds":sum(durations)/len(durations) if durations else None}

def append_case_event(path: str|Path, event: dict[str,Any]) -> None:
    """Persist immutable workflow snapshots/events in a restricted offline ledger."""
    target=Path(path); target.parent.mkdir(parents=True,exist_ok=True)
    import os
    try: os.chmod(target.parent.resolve(),0o700)
    except OSError: pass
    with target.open("a",encoding="utf-8") as stream: stream.write(json.dumps(event,sort_keys=True,default=lambda value:value.isoformat())+"\n")

def append_case_snapshot(path: str|Path, case: AnnotationCase, *, intake_records: str|Path) -> None:
    """Append a versioned task snapshot only for an image in controlled intake."""
    records_path=Path(intake_records)
    if not records_path.is_file(): raise ValueError("private intake registry is unavailable")
    known={json.loads(line).get("image_id") for line in records_path.read_text(encoding="utf-8").splitlines() if line.strip()}
    if case.image_id not in known: raise ValueError("annotation case is not linked to a validated intake image")
    target=Path(path); previous=None
    if target.is_file():
        for line in target.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row=json.loads(line)
                if row.get("image_id")==case.image_id: previous=row
    current=case.model_dump(mode="json")
    if previous and len(current["history"])<=len(previous.get("history",[])):
        raise ValueError("annotation snapshot must append new history events; previous review cannot be overwritten")
    append_case_event(target,current)

