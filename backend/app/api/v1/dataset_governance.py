"""Rights, annotation, readiness, and immutable release workflows for datasets."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import accessible_jurisdiction_ids, ensure_jurisdiction, get_current_user, require_roles
from app.api.v1.datasets import _DATASET_MANAGERS, _private_storage_root, _safe_private_path, _visible_collection
from app.core.config import settings
from app.db import get_db
from app.models.entities import (
    DatasetAnnotation, DatasetAnnotationReview, DatasetAnnotationTask, DatasetCollection,
    DatasetExportLog, DatasetImage, DatasetImport, DatasetRelease, DatasetRightsReview, User, UserRole,
)
from app.schemas.datasets import (
    DatasetAdjudication, DatasetAnnotationDecision, DatasetAnnotationSubmission,
    DatasetAnnotationTaskCreate, DatasetReleaseCreate, DatasetReleaseDecision, DatasetRightsDecision,
)
from app.services.audit import record_audit

router = APIRouter(prefix="/datasets", tags=["Dataset governance"])
_RIGHTS_ACTIONS = {"verify": "VERIFIED", "reject": "REJECTED", "expire": "EXPIRED", "revoke": "REVOKED"}
_CATEGORIES = {"LEAKAGE", "PIPE_DAMAGE", "TAP_DAMAGE", "TANK_OVERFLOW", "TANK_DAMAGE", "CORROSION", "VALVE_DAMAGE", "OTHER_DAMAGE", "UNCERTAIN"}


def _require_collection(db: Session, actor: User, collection_id: UUID) -> DatasetCollection:
    return _visible_collection(db, actor, collection_id)


def _collection_image(db: Session, collection: DatasetCollection, image_id: UUID) -> DatasetImage:
    image = db.scalar(select(DatasetImage).where(
        DatasetImage.id == image_id, DatasetImage.collection_id == collection.id,
        DatasetImage.department_id == collection.department_id,
        DatasetImage.jurisdiction_id == collection.jurisdiction_id,
    ))
    if image is None:
        raise HTTPException(status_code=404, detail="Dataset image not found")
    return image


def _worker_for_collection(db: Session, collection: DatasetCollection, user_id: UUID) -> User:
    worker = db.get(User, user_id)
    if (worker is None or not worker.is_active or worker.role != UserRole.FIELD_WORKER
            or worker.department_id != collection.department_id):
        raise HTTPException(status_code=422, detail="Annotator must be an active field worker in this department")
    try:
        ensure_jurisdiction(db, worker, collection.jurisdiction_id)
    except HTTPException:
        raise HTTPException(status_code=422, detail="Annotator is not authorized for this collection jurisdiction") from None
    return worker


@router.get("/{collection_id}/annotators")
def list_collection_annotators(collection_id: UUID, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    candidates = db.scalars(select(User).where(
        User.is_active.is_(True), User.role == UserRole.FIELD_WORKER,
        User.department_id == collection.department_id,
    ).order_by(User.full_name, User.id).limit(250)).all()
    return [{"id": str(worker.id), "full_name": worker.full_name,
        "department_id": str(worker.department_id), "jurisdiction": worker.jurisdiction}
        for worker in candidates if collection.jurisdiction_id in (accessible_jurisdiction_ids(db, worker) or set())]


def _manager_task(db: Session, actor: User, collection_id: UUID, task_id: UUID) -> tuple[DatasetCollection, DatasetAnnotationTask]:
    collection = _require_collection(db, actor, collection_id)
    task = db.scalar(select(DatasetAnnotationTask).where(
        DatasetAnnotationTask.id == task_id,
        DatasetAnnotationTask.collection_id == collection.id,
        DatasetAnnotationTask.department_id == collection.department_id,
        DatasetAnnotationTask.jurisdiction_id == collection.jurisdiction_id,
    ))
    if task is None:
        raise HTTPException(status_code=404, detail="Annotation task not found")
    return collection, task


def _task_read(db: Session, task: DatasetAnnotationTask) -> dict:
    annotator = db.get(User, task.assigned_annotator_id)
    annotation = db.scalar(select(DatasetAnnotation).where(DatasetAnnotation.task_id == task.id))
    reviews = db.scalars(select(DatasetAnnotationReview).where(
        DatasetAnnotationReview.annotation_id == annotation.id
    ).order_by(DatasetAnnotationReview.reviewed_at, DatasetAnnotationReview.id)).all() if annotation else []
    return {
        "id": str(task.id), "image_id": str(task.image_id), "collection_id": str(task.collection_id),
        "assigned_annotator_id": str(task.assigned_annotator_id),
        "annotator_name": annotator.full_name if annotator else "Unavailable",
        "assigned_by_id": str(task.assigned_by_id), "status": task.status,
        "created_at": task.created_at, "submitted_at": task.submitted_at, "closed_at": task.closed_at,
        "annotation": ({"id": str(annotation.id), "annotator_id": str(annotation.annotator_id),
            "category_id": annotation.category_id, "notes": annotation.notes, "status": annotation.status,
            "submitted_at": annotation.submitted_at,
            "history": [{"id": str(row.id), "actor_id": str(row.actor_id), "action": row.action,
                "category_id": row.category_id, "reason": row.reason, "reviewed_at": row.reviewed_at} for row in reviews]}
            if annotation else None),
    }


def _latest_rights_review(db: Session, image_id: UUID):
    return db.scalar(select(DatasetRightsReview).where(
        DatasetRightsReview.image_id == image_id
    ).order_by(DatasetRightsReview.reviewed_at.desc(), DatasetRightsReview.id.desc()).limit(1))


def _image_read(db: Session, image: DatasetImage) -> dict:
    latest = _latest_rights_review(db, image.id)
    return {
        "id": str(image.id), "collection_id": str(image.collection_id), "import_id": str(image.import_id),
        "content_type": image.content_type, "file_size_bytes": image.file_size_bytes,
        "image_width": image.image_width, "image_height": image.image_height,
        "source_type": image.source_type, "source_organization": image.source_organization,
        "source_reference": image.source_reference, "source_license": image.source_license,
        "permission_reference": image.permission_reference, "intended_usage": image.intended_usage,
        "consent_status": image.consent_status, "consent_reference": image.consent_reference,
        "rights_status": image.rights_status, "annotation_status": image.annotation_status,
        "rights_reviewer_id": str(latest.reviewer_id) if latest else None,
        "rights_reviewed_at": latest.reviewed_at if latest else None,
        "rights_evidence_reference": latest.evidence_reference if latest else None,
        "created_at": image.created_at,
    }


def _annotation_candidates(db: Session, collection: DatasetCollection) -> list[tuple[DatasetImage, DatasetAnnotation]]:
    rows = db.execute(select(DatasetImage, DatasetAnnotation).join(
        DatasetAnnotation, DatasetAnnotation.image_id == DatasetImage.id,
    ).where(
        DatasetImage.collection_id == collection.id,
        DatasetImage.department_id == collection.department_id,
        DatasetImage.jurisdiction_id == collection.jurisdiction_id,
        DatasetImage.rights_status == "VERIFIED",
        DatasetAnnotation.status.in_(("VERIFIED", "ADJUDICATED")),
        DatasetAnnotation.category_id != "UNCERTAIN",
    ).order_by(DatasetImage.id, DatasetAnnotation.submitted_at.desc())).all()
    grouped: dict[UUID, list[tuple[DatasetImage, DatasetAnnotation]]] = {}
    for image, annotation in rows:
        grouped.setdefault(image.id, []).append((image, annotation))
    # An explicit adjudication is authoritative; absent one, conflicting independent labels remain excluded.
    resolved = []
    for group in grouped.values():
        adjudicated = [row for row in group if row[1].status == "ADJUDICATED"]
        if adjudicated:
            resolved.append(adjudicated[0])
        elif len({annotation.category_id for _, annotation in group}) == 1:
            resolved.append(group[0])
    return resolved


def _eligible_image(image: DatasetImage) -> bool:
    if image.rights_status != "VERIFIED" or not image.source_license.strip() or not image.permission_reference.strip():
        return False
    if image.source_type == "citizen_complaint":
        return image.consent_status == "documented" and bool(image.consent_reference and image.consent_reference.strip())
    return True


def _stored_image_matches(image: DatasetImage) -> bool:
    """Confirm the private object still matches the immutable ingest digest."""
    try:
        path = _safe_private_path(image.storage_key)
        digest = hashlib.sha256()
        with path.open("rb") as stored:
            for chunk in iter(lambda: stored.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest() == image.content_sha256
    except (HTTPException, OSError):
        return False


def _release_manifest(db: Session, collection: DatasetCollection, version: str, valid_image_ids: set[UUID] | None = None) -> dict:
    candidates = _annotation_candidates(db, collection)
    records = []
    for image, annotation in candidates:
        if not _eligible_image(image):
            continue
        file_valid = image.id in valid_image_ids if valid_image_ids is not None else _stored_image_matches(image)
        if not file_valid:
            continue
        records.append({
            "image_id": str(image.id), "content_sha256": image.content_sha256,
            "content_type": image.content_type, "image_width": image.image_width,
            "image_height": image.image_height, "category_id": annotation.category_id,
            "annotation_id": str(annotation.id), "annotator_id": str(annotation.annotator_id),
            "rights_status": image.rights_status, "source_type": image.source_type,
            "source_license": image.source_license, "permission_reference": image.permission_reference,
            "consent_status": image.consent_status, "consent_reference": image.consent_reference,
        })
    records.sort(key=lambda row: row["image_id"])
    return {"version": version, "collection_id": str(collection.id), "created_at": datetime.now(timezone.utc).isoformat(), "records": records}


def _release_read(release: DatasetRelease) -> dict:
    return {
        "id": str(release.id), "collection_id": str(release.collection_id), "version": release.version,
        "created_by_id": str(release.created_by_id), "status": release.status,
        "manifest_sha256": release.manifest_sha256, "image_count": len(release.manifest.get("records", [])),
        "approved_by_id": str(release.approved_by_id) if release.approved_by_id else None,
        "approved_at": release.approved_at, "decision_reason": release.decision_reason,
        "created_at": release.created_at,
    }


@router.get("/{collection_id}/rights-queue")
def rights_queue(collection_id: UUID, status: str = Query(default="PENDING_VERIFICATION"), limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    if status not in {"PENDING_VERIFICATION", "VERIFIED", "REJECTED", "EXPIRED", "REVOKED"}:
        raise HTTPException(status_code=422, detail="Unsupported rights status")
    collection = _require_collection(db, actor, collection_id)
    rows = db.scalars(select(DatasetImage).where(
        DatasetImage.collection_id == collection.id, DatasetImage.department_id == collection.department_id,
        DatasetImage.jurisdiction_id == collection.jurisdiction_id, DatasetImage.rights_status == status,
    ).order_by(DatasetImage.created_at, DatasetImage.id).offset(offset).limit(limit)).all()
    return [_image_read(db, image) for image in rows]


@router.post("/{collection_id}/images/{image_id}/rights")
def decide_image_rights(collection_id: UUID, image_id: UUID, payload: DatasetRightsDecision, request: Request, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    image = _collection_image(db, collection, image_id)
    target = _RIGHTS_ACTIONS[payload.action]
    allowed = {
        "PENDING_VERIFICATION": {"VERIFIED", "REJECTED"},
        "VERIFIED": {"EXPIRED", "REVOKED"},
        "REJECTED": set(), "EXPIRED": set(), "REVOKED": set(),
    }
    if target not in allowed[image.rights_status]:
        raise HTTPException(status_code=409, detail="This rights status transition is not permitted")
    consent_reference = payload.consent_reference or image.consent_reference
    if target == "VERIFIED":
        if not image.source_license.strip() or image.source_license.strip().casefold() in {"unknown", "unverified", "none", "n/a"}:
            raise HTTPException(status_code=422, detail="A specific source license is required before verification")
        if not image.permission_reference.strip() or image.permission_reference.strip().casefold() in {"unknown", "unverified", "none", "n/a"}:
            raise HTTPException(status_code=422, detail="A specific permission reference is required before verification")
        if image.source_type == "citizen_complaint" and (image.consent_status != "documented" or not consent_reference):
            raise HTTPException(status_code=422, detail="Citizen images require documented purpose-specific consent")
    event = DatasetRightsReview(
        image_id=image.id, collection_id=collection.id, department_id=collection.department_id,
        jurisdiction_id=collection.jurisdiction_id, reviewer_id=actor.id, from_status=image.rights_status,
        to_status=target, evidence_reference=payload.evidence_reference.strip(),
        consent_reference=consent_reference, reason=payload.reason.strip(),
    )
    image.rights_status = target
    if payload.consent_reference:
        image.consent_reference = payload.consent_reference.strip()
    db.add(event)
    record_audit(db, request, actor, f"dataset_rights.{target.casefold()}", "dataset_image", str(image.id), {
        "collection_id": str(collection.id), "from_status": event.from_status, "to_status": target,
    })
    db.commit()
    db.refresh(event)
    return {**_image_read(db, image), "review_id": str(event.id), "reason": event.reason}


@router.get("/{collection_id}/images/{image_id}/rights-history")
def image_rights_history(collection_id: UUID, image_id: UUID, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    image = _collection_image(db, collection, image_id)
    rows = db.scalars(select(DatasetRightsReview).where(
        DatasetRightsReview.image_id == image.id, DatasetRightsReview.collection_id == collection.id,
        DatasetRightsReview.department_id == collection.department_id,
        DatasetRightsReview.jurisdiction_id == collection.jurisdiction_id,
    ).order_by(DatasetRightsReview.reviewed_at, DatasetRightsReview.id)).all()
    return [{"id": str(row.id), "reviewer_id": str(row.reviewer_id), "from_status": row.from_status,
        "to_status": row.to_status, "evidence_reference": row.evidence_reference,
        "consent_reference": row.consent_reference, "reason": row.reason, "reviewed_at": row.reviewed_at} for row in rows]


@router.get("/{collection_id}/readiness")
def dataset_readiness(collection_id: UUID, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    scope = (DatasetImage.collection_id == collection.id, DatasetImage.department_id == collection.department_id, DatasetImage.jurisdiction_id == collection.jurisdiction_id)
    def image_count(*extra):
        return int(db.scalar(select(func.count()).select_from(DatasetImage).where(*scope, *extra)) or 0)
    annotation_status_counts = dict(db.execute(select(DatasetAnnotation.status, func.count()).where(
        DatasetAnnotation.collection_id == collection.id, DatasetAnnotation.department_id == collection.department_id,
        DatasetAnnotation.jurisdiction_id == collection.jurisdiction_id,
    ).group_by(DatasetAnnotation.status)).all())
    category_counts: dict[str, int] = {}
    for _, annotation in _annotation_candidates(db, collection):
        category_counts[annotation.category_id] = category_counts.get(annotation.category_id, 0) + 1
    image_rows = db.scalars(select(DatasetImage).where(*scope)).all()
    storage_valid = 0
    storage_missing = 0
    storage_corrupt = 0
    valid_image_ids: set[UUID] = set()
    for image in image_rows:
        try:
            path = _safe_private_path(image.storage_key)
        except HTTPException:
            storage_missing += 1
            continue
        if _stored_image_matches(image) and image.ingestion_status == "ACCEPTED":
            storage_valid += 1
            valid_image_ids.add(image.id)
        else:
            storage_corrupt += 1
    eligible_images = len(_release_manifest(db, collection, "readiness", valid_image_ids)["records"])
    imported = int(db.scalar(select(func.coalesce(func.sum(DatasetImport.accepted_count), 0)).where(
        DatasetImport.collection_id == collection.id, DatasetImport.department_id == collection.department_id,
        DatasetImport.jurisdiction_id == collection.jurisdiction_id, DatasetImport.status == "COMPLETED",
    )) or 0)
    return {
        "collection_id": str(collection.id), "total_imported_images": imported,
        "total_image_records": image_count(), "valid_images": storage_valid,
        "missing_storage_files": storage_missing,
        "corrupt_storage_files": storage_corrupt,
        "rights_verified": image_count(DatasetImage.rights_status == "VERIFIED"),
        "rights_pending": image_count(DatasetImage.rights_status == "PENDING_VERIFICATION"),
        "rights_rejected": image_count(DatasetImage.rights_status == "REJECTED"),
        "rights_expired": image_count(DatasetImage.rights_status == "EXPIRED"),
        "rights_revoked": image_count(DatasetImage.rights_status == "REVOKED"),
        "annotated_images": int(db.scalar(select(func.count(func.distinct(DatasetAnnotation.image_id))).where(
            DatasetAnnotation.collection_id == collection.id, DatasetAnnotation.department_id == collection.department_id,
            DatasetAnnotation.jurisdiction_id == collection.jurisdiction_id,
        )) or 0),
        "verified_annotations": annotation_status_counts.get("VERIFIED", 0) + annotation_status_counts.get("ADJUDICATED", 0),
        "rejected_annotations": annotation_status_counts.get("REJECTED", 0),
        "counts_by_category": category_counts, "eligible_for_future_release": eligible_images,
    }


@router.get("/{collection_id}/annotation-tasks")
def list_annotation_tasks(collection_id: UUID, limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    tasks = db.scalars(select(DatasetAnnotationTask).where(
        DatasetAnnotationTask.collection_id == collection.id,
        DatasetAnnotationTask.department_id == collection.department_id,
        DatasetAnnotationTask.jurisdiction_id == collection.jurisdiction_id,
    ).order_by(DatasetAnnotationTask.created_at.desc()).offset(offset).limit(limit)).all()
    return [_task_read(db, task) for task in tasks]


@router.post("/{collection_id}/annotation-tasks", status_code=201)
def assign_annotation_task(collection_id: UUID, payload: DatasetAnnotationTaskCreate, request: Request, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    image = _collection_image(db, collection, payload.image_id)
    if image.rights_status != "VERIFIED":
        raise HTTPException(status_code=409, detail="Rights must be verified before annotation assignment")
    annotator = _worker_for_collection(db, collection, payload.annotator_id)
    existing = db.scalar(select(DatasetAnnotationTask.id).where(
        DatasetAnnotationTask.image_id == image.id,
        DatasetAnnotationTask.status.in_(("ASSIGNED", "SUBMITTED", "ADJUDICATION_REQUIRED")),
    ).limit(1))
    if existing:
        raise HTTPException(status_code=409, detail="This image already has an active annotation task")
    task = DatasetAnnotationTask(
        image_id=image.id, collection_id=collection.id, department_id=collection.department_id,
        jurisdiction_id=collection.jurisdiction_id, assigned_annotator_id=annotator.id,
        assigned_by_id=actor.id, status="ASSIGNED",
    )
    image.annotation_status = "IN_PROGRESS"
    db.add(task)
    record_audit(db, request, actor, "dataset_annotation.task_assigned", "dataset_image", str(image.id), {
        "collection_id": str(collection.id), "task_id": str(task.id), "annotator_id": str(annotator.id),
    })
    db.commit()
    db.refresh(task)
    return _task_read(db, task)


@router.get("/annotation-tasks/mine")
def my_annotation_tasks(status: str | None = None, limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    if actor.role != UserRole.FIELD_WORKER:
        raise HTTPException(status_code=403, detail="Assigned annotation tasks are for authorized field workers")
    query = select(DatasetAnnotationTask).where(
        DatasetAnnotationTask.assigned_annotator_id == actor.id,
        DatasetAnnotationTask.department_id == actor.department_id,
    )
    if status:
        query = query.where(DatasetAnnotationTask.status == status.upper())
    tasks = db.scalars(query.order_by(DatasetAnnotationTask.created_at.desc()).offset(offset).limit(limit)).all()
    return [_task_read(db, task) for task in tasks]


@router.get("/annotation-tasks/{task_id}/image")
def assigned_annotation_image(task_id: UUID, request: Request, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    if actor.role != UserRole.FIELD_WORKER:
        raise HTTPException(status_code=404, detail="Annotation task not found")
    task = db.scalar(select(DatasetAnnotationTask).where(
        DatasetAnnotationTask.id == task_id, DatasetAnnotationTask.assigned_annotator_id == actor.id,
        DatasetAnnotationTask.department_id == actor.department_id,
        DatasetAnnotationTask.status.in_(("ASSIGNED", "SUBMITTED", "ADJUDICATION_REQUIRED")),
    ))
    if task is None:
        raise HTTPException(status_code=404, detail="Annotation task not found")
    image = db.get(DatasetImage, task.image_id)
    if image is None or image.rights_status != "VERIFIED":
        raise HTTPException(status_code=404, detail="Dataset image not found")
    ensure_jurisdiction(db, actor, task.jurisdiction_id)
    path = _safe_private_path(image.storage_key)
    record_audit(db, request, actor, "dataset_annotation.image_viewed", "dataset_image", str(image.id), {"task_id": str(task.id)})
    db.commit()
    return FileResponse(path, media_type=image.content_type, filename=f"annotation-{image.id}{Path(image.storage_key).suffix}",
        content_disposition_type="inline", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.post("/annotation-tasks/{task_id}/submission", status_code=201)
def submit_annotation(task_id: UUID, payload: DatasetAnnotationSubmission, request: Request, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    if actor.role != UserRole.FIELD_WORKER:
        raise HTTPException(status_code=403, detail="Only the assigned field worker may submit this annotation")
    task = db.scalar(select(DatasetAnnotationTask).where(
        DatasetAnnotationTask.id == task_id, DatasetAnnotationTask.assigned_annotator_id == actor.id,
        DatasetAnnotationTask.department_id == actor.department_id,
    ))
    if task is None:
        raise HTTPException(status_code=404, detail="Annotation task not found")
    ensure_jurisdiction(db, actor, task.jurisdiction_id)
    if task.status != "ASSIGNED":
        raise HTTPException(status_code=409, detail="This annotation task no longer accepts a submission")
    image = db.get(DatasetImage, task.image_id)
    if image is None or image.rights_status != "VERIFIED":
        raise HTTPException(status_code=409, detail="Current image rights do not permit annotation access")
    annotation = DatasetAnnotation(
        task_id=task.id, image_id=task.image_id, collection_id=task.collection_id,
        department_id=task.department_id, jurisdiction_id=task.jurisdiction_id,
        annotator_id=actor.id, category_id=payload.category_id, notes=payload.notes.strip(), status="PENDING_REVIEW",
    )
    task.status = "SUBMITTED"
    task.submitted_at = datetime.now(timezone.utc)
    db.add(annotation)
    db.flush()
    db.add(DatasetAnnotationReview(
        annotation_id=annotation.id, image_id=annotation.image_id, collection_id=annotation.collection_id,
        department_id=annotation.department_id, jurisdiction_id=annotation.jurisdiction_id,
        actor_id=actor.id, action="SUBMITTED", category_id=annotation.category_id,
        reason="Annotation submitted by assigned annotator.",
    ))
    record_audit(db, request, actor, "dataset_annotation.submitted", "dataset_image", str(task.image_id), {"task_id": str(task.id), "annotation_id": str(annotation.id)})
    db.commit()
    return _task_read(db, task)


@router.post("/{collection_id}/annotations/{annotation_id}/review")
def review_annotation(collection_id: UUID, annotation_id: UUID, payload: DatasetAnnotationDecision, request: Request, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    annotation = db.scalar(select(DatasetAnnotation).where(
        DatasetAnnotation.id == annotation_id, DatasetAnnotation.collection_id == collection.id,
        DatasetAnnotation.department_id == collection.department_id,
        DatasetAnnotation.jurisdiction_id == collection.jurisdiction_id,
    ))
    if annotation is None:
        raise HTTPException(status_code=404, detail="Annotation not found")
    if actor.id == annotation.annotator_id:
        raise HTTPException(status_code=403, detail="Annotators cannot review their own annotation")
    if annotation.status != "PENDING_REVIEW":
        raise HTTPException(status_code=409, detail="This annotation is no longer awaiting independent review")
    if payload.action == "verify" and payload.category_id not in (None, annotation.category_id):
        raise HTTPException(status_code=409, detail="A different category must be recorded as a disagreement")
    if payload.action == "disagree" and (payload.category_id is None or payload.category_id == annotation.category_id):
        raise HTTPException(status_code=422, detail="Disagreement must record a different taxonomy category")
    task = db.get(DatasetAnnotationTask, annotation.task_id)
    image = db.get(DatasetImage, annotation.image_id)
    action = {"verify": "VERIFIED", "reject": "REJECTED", "disagree": "DISAGREEMENT"}[payload.action]
    annotation.status = action if action != "DISAGREEMENT" else "DISAGREEMENT"
    if action == "DISAGREEMENT":
        task.status = "ADJUDICATION_REQUIRED"
        image.annotation_status = "IN_PROGRESS"
    elif action == "VERIFIED":
        task.status = "COMPLETED"; task.closed_at = datetime.now(timezone.utc); image.annotation_status = "VERIFIED"
    else:
        task.status = "REJECTED"; task.closed_at = datetime.now(timezone.utc); image.annotation_status = "REJECTED"
    db.add(DatasetAnnotationReview(
        annotation_id=annotation.id, image_id=annotation.image_id, collection_id=collection.id,
        department_id=collection.department_id, jurisdiction_id=collection.jurisdiction_id,
        actor_id=actor.id, action=action, category_id=payload.category_id or annotation.category_id,
        reason=payload.reason.strip(),
    ))
    record_audit(db, request, actor, f"dataset_annotation.{action.casefold()}", "dataset_image", str(image.id), {
        "collection_id": str(collection.id), "annotation_id": str(annotation.id), "task_id": str(task.id),
    })
    db.commit()
    return _task_read(db, task)


@router.post("/{collection_id}/annotations/{annotation_id}/adjudicate")
def adjudicate_annotation(collection_id: UUID, annotation_id: UUID, payload: DatasetAdjudication, request: Request, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    annotation = db.scalar(select(DatasetAnnotation).where(
        DatasetAnnotation.id == annotation_id, DatasetAnnotation.collection_id == collection.id,
        DatasetAnnotation.department_id == collection.department_id,
        DatasetAnnotation.jurisdiction_id == collection.jurisdiction_id,
    ))
    if annotation is None:
        raise HTTPException(status_code=404, detail="Annotation not found")
    if annotation.status != "DISAGREEMENT":
        raise HTTPException(status_code=409, detail="Only a disputed annotation can be adjudicated")
    if actor.id == annotation.annotator_id:
        raise HTTPException(status_code=403, detail="The original annotator cannot adjudicate this annotation")
    prior_disagreement = db.scalar(select(DatasetAnnotationReview.id).where(
        DatasetAnnotationReview.annotation_id == annotation.id,
        DatasetAnnotationReview.action == "DISAGREEMENT", DatasetAnnotationReview.actor_id == actor.id,
    ).limit(1))
    if prior_disagreement:
        raise HTTPException(status_code=403, detail="The disagreement reviewer cannot adjudicate the same annotation")
    task = db.get(DatasetAnnotationTask, annotation.task_id)
    image = db.get(DatasetImage, annotation.image_id)
    annotation.category_id = payload.category_id
    annotation.status = "ADJUDICATED"
    task.status = "COMPLETED"; task.closed_at = datetime.now(timezone.utc)
    image.annotation_status = "VERIFIED"
    db.add(DatasetAnnotationReview(
        annotation_id=annotation.id, image_id=annotation.image_id, collection_id=collection.id,
        department_id=collection.department_id, jurisdiction_id=collection.jurisdiction_id,
        actor_id=actor.id, action="ADJUDICATED", category_id=payload.category_id,
        reason=payload.reason.strip(),
    ))
    record_audit(db, request, actor, "dataset_annotation.adjudicated", "dataset_image", str(image.id), {
        "collection_id": str(collection.id), "annotation_id": str(annotation.id), "task_id": str(task.id),
    })
    db.commit()
    return _task_read(db, task)


@router.get("/{collection_id}/releases")
def list_releases(collection_id: UUID, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    releases = db.scalars(select(DatasetRelease).where(
        DatasetRelease.collection_id == collection.id, DatasetRelease.department_id == collection.department_id,
        DatasetRelease.jurisdiction_id == collection.jurisdiction_id,
    ).order_by(DatasetRelease.created_at.desc())).all()
    return [_release_read(item) for item in releases]


@router.post("/{collection_id}/releases", status_code=201)
def create_release(collection_id: UUID, payload: DatasetReleaseCreate, request: Request, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    if collection.status != "active":
        raise HTTPException(status_code=409, detail="Archived collections cannot create releases")
    manifest = _release_manifest(db, collection, payload.version)
    if not manifest["records"]:
        raise HTTPException(status_code=409, detail="No currently eligible verified images are available for release")
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    release = DatasetRelease(
        collection_id=collection.id, department_id=collection.department_id,
        jurisdiction_id=collection.jurisdiction_id, version=payload.version,
        created_by_id=actor.id, status="PENDING_APPROVAL", manifest=manifest,
        manifest_sha256=hashlib.sha256(canonical).hexdigest(),
    )
    db.add(release)
    db.flush()
    record_audit(db, request, actor, "dataset_release.created", "dataset_release", str(release.id), {
        "collection_id": str(collection.id), "version": release.version,
        "image_count": len(manifest["records"]), "manifest_sha256": release.manifest_sha256,
    })
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=409, detail="Release version already exists or could not be saved") from None
    db.refresh(release)
    return _release_read(release)


@router.get("/{collection_id}/releases/{release_id}")
def get_release(collection_id: UUID, release_id: UUID, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    release = db.scalar(select(DatasetRelease).where(
        DatasetRelease.id == release_id, DatasetRelease.collection_id == collection.id,
        DatasetRelease.department_id == collection.department_id, DatasetRelease.jurisdiction_id == collection.jurisdiction_id,
    ))
    if release is None:
        raise HTTPException(status_code=404, detail="Dataset release not found")
    return {**_release_read(release), "manifest": release.manifest}


@router.post("/{collection_id}/releases/{release_id}/decision")
def decide_release(collection_id: UUID, release_id: UUID, payload: DatasetReleaseDecision, request: Request, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    release = db.scalar(select(DatasetRelease).where(
        DatasetRelease.id == release_id, DatasetRelease.collection_id == collection.id,
        DatasetRelease.department_id == collection.department_id, DatasetRelease.jurisdiction_id == collection.jurisdiction_id,
    ))
    if release is None:
        raise HTTPException(status_code=404, detail="Dataset release not found")
    if release.status != "PENDING_APPROVAL":
        raise HTTPException(status_code=409, detail="This release already has a decision")
    if payload.action == "approve" and actor.id == release.created_by_id:
        raise HTTPException(status_code=403, detail="Release creators cannot approve their own release")
    canonical = json.dumps(release.manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if hashlib.sha256(canonical).hexdigest() != release.manifest_sha256:
        raise HTTPException(status_code=409, detail="Release manifest integrity check failed")
    if payload.action == "approve":
        for entry in release.manifest.get("records", []):
            image = _collection_image(db, collection, UUID(entry["image_id"]))
            if not _eligible_image(image) or image.content_sha256 != entry["content_sha256"]:
                raise HTTPException(status_code=409, detail="Release contains an image whose rights or source record changed")
            annotation = db.get(DatasetAnnotation, UUID(entry["annotation_id"]))
            if annotation is None or annotation.image_id != image.id or annotation.status not in ("VERIFIED", "ADJUDICATED") or annotation.category_id != entry["category_id"]:
                raise HTTPException(status_code=409, detail="Release contains an annotation that is no longer verified")
        release.status = "APPROVED"
        release.approved_by_id = actor.id
        release.approved_at = datetime.now(timezone.utc)
    else:
        release.status = "REJECTED"
    release.decision_reason = payload.reason.strip()
    record_audit(db, request, actor, f"dataset_release.{payload.action}d" if payload.action == "approve" else "dataset_release.rejected", "dataset_release", str(release.id), {
        "collection_id": str(collection.id), "version": release.version,
        "manifest_sha256": release.manifest_sha256,
    })
    db.commit()
    return _release_read(release)


@router.post("/{collection_id}/releases/{release_id}/export")
def export_release(collection_id: UUID, release_id: UUID, request: Request, background: BackgroundTasks, db: Session = Depends(get_db), actor: User = Depends(require_roles(*_DATASET_MANAGERS))):
    collection = _require_collection(db, actor, collection_id)
    release = db.scalar(select(DatasetRelease).where(
        DatasetRelease.id == release_id, DatasetRelease.collection_id == collection.id,
        DatasetRelease.department_id == collection.department_id, DatasetRelease.jurisdiction_id == collection.jurisdiction_id,
    ))
    if release is None:
        raise HTTPException(status_code=404, detail="Dataset release not found")
    if release.status != "APPROVED":
        raise HTTPException(status_code=409, detail="Only approved releases can be exported")
    canonical = json.dumps(release.manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if hashlib.sha256(canonical).hexdigest() != release.manifest_sha256:
        raise HTTPException(status_code=409, detail="Release manifest integrity check failed")
    storage_root = _private_storage_root()
    descriptor, name = tempfile.mkstemp(prefix=".dataset-export-", suffix=".zip", dir=storage_root)
    os.close(descriptor)
    export_path = Path(name)
    try:
        total_bytes = 0
        with zipfile.ZipFile(export_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for entry in release.manifest.get("records", []):
                image = _collection_image(db, collection, UUID(entry["image_id"]))
                if not _eligible_image(image) or image.content_sha256 != entry["content_sha256"]:
                    raise HTTPException(status_code=409, detail="An image in this release is no longer eligible")
                annotation = db.get(DatasetAnnotation, UUID(entry["annotation_id"]))
                if annotation is None or annotation.status not in ("VERIFIED", "ADJUDICATED") or annotation.category_id != entry["category_id"]:
                    raise HTTPException(status_code=409, detail="An annotation in this release is no longer verified")
                path = _safe_private_path(image.storage_key)
                data = path.read_bytes()
                if hashlib.sha256(data).hexdigest() != entry["content_sha256"]:
                    raise HTTPException(status_code=409, detail="An exported image failed its content hash check")
                total_bytes += len(data)
                if total_bytes > settings.dataset_import_max_uncompressed_bytes:
                    raise HTTPException(status_code=413, detail="Release exceeds the configured export size limit")
                suffix = ".jpg" if image.content_type == "image/jpeg" else ".png" if image.content_type == "image/png" else ".webp"
                archive.writestr(f"images/{image.id}{suffix}", data)
            archive.writestr("manifest.json", json.dumps(release.manifest, sort_keys=True, indent=2))
        archive_digest = hashlib.sha256()
        with export_path.open("rb") as exported:
            for chunk in iter(lambda: exported.read(1024 * 1024), b""):
                archive_digest.update(chunk)
        archive_hash = archive_digest.hexdigest()
        db.add(DatasetExportLog(
            release_id=release.id, collection_id=collection.id, department_id=collection.department_id,
            jurisdiction_id=collection.jurisdiction_id, actor_id=actor.id,
            manifest_sha256=release.manifest_sha256, archive_sha256=archive_hash,
            image_count=len(release.manifest.get("records", [])),
        ))
        record_audit(db, request, actor, "dataset_release.exported", "dataset_release", str(release.id), {
            "collection_id": str(collection.id), "manifest_sha256": release.manifest_sha256,
            "archive_sha256": archive_hash, "image_count": len(release.manifest.get("records", [])),
        })
        db.commit()
    except Exception:
        db.rollback()
        export_path.unlink(missing_ok=True)
        raise
    background.add_task(export_path.unlink, missing_ok=True)
    return FileResponse(export_path, media_type="application/zip", filename=f"dataset-{release.version}.zip",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"}, background=background)
