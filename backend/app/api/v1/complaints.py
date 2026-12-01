import os
import re
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import accessible_jurisdiction_ids, ensure_jurisdiction, get_current_user, primary_jurisdiction_id, require_roles
from app.core.config import settings
from app.db import get_db
from app.models.entities import (Assignment, Complaint, ComplaintImage, ComplaintStatus, FieldWorker, Jurisdiction, Notification, Priority, User, UserRole)
from app.schemas.complaints import AssignmentCreate, ComplaintCreate, ComplaintRead, ComplaintStatusUpdate, ImageRead
from app.schemas.image_quality import ImageQualityRead
from app.services.audit import record_audit
from app.services.image_validation import validate_and_normalize_image
from ai.inspection.preprocessing.image_quality import assess_image_quality

router = APIRouter(prefix="/complaints", tags=["Complaints"])
STAFF = (UserRole.FIELD_WORKER, UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN)


def _complaint_or_404(db: Session, complaint_id: uuid.UUID) -> Complaint:
    complaint = db.scalar(select(Complaint).options(selectinload(Complaint.images), selectinload(Complaint.assignments)).where(Complaint.id == complaint_id))
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")
    return complaint


def _can_read(db: Session, user: User, complaint: Complaint) -> bool:
    if user.role == UserRole.SUPER_ADMIN:
        return True
    if user.role == UserRole.CITIZEN:
        return complaint.reporter_id == user.id
    if user.role == UserRole.FIELD_WORKER:
        return db.scalar(select(Assignment.id).join(FieldWorker).where(
            Assignment.complaint_id == complaint.id,
            Assignment.jurisdiction_id == complaint.jurisdiction_id,
            FieldWorker.user_id == user.id,
        ).limit(1)) is not None
    if user.role == UserRole.DEPARTMENT_ADMIN:
        allowed = accessible_jurisdiction_ids(db, user)
        return bool(allowed and complaint.jurisdiction_id in allowed)
    return False


@router.post("", response_model=ComplaintRead, status_code=201)
def create_complaint(payload: ComplaintCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.CITIZEN))):
    jurisdiction_id = primary_jurisdiction_id(db, user)
    jurisdiction = db.get(Jurisdiction, jurisdiction_id) if jurisdiction_id else None
    if not jurisdiction or not jurisdiction.is_active:
        raise HTTPException(status_code=403, detail="Your account has no active complaint jurisdiction")
    values = payload.model_dump()
    latitude, longitude = values.get("latitude"), values.get("longitude")
    if latitude is not None and longitude is not None:
        values["location_geom"] = f"POINT({longitude} {latitude})"
    values["area"] = values.get("area") or jurisdiction.name
    complaint = Complaint(public_id=f"JR-{datetime.now(timezone.utc):%Y}-{uuid.uuid4().hex[:8].upper()}", reporter_id=user.id, jurisdiction=jurisdiction.name, jurisdiction_id=jurisdiction.id, **values)
    db.add(complaint)
    db.flush()
    record_audit(db, request, user, "complaint.created", "complaint", str(complaint.id), {"public_id": complaint.public_id})
    db.commit()
    db.refresh(complaint)
    return complaint


@router.get("", response_model=list[ComplaintRead])
def list_complaints(status_filter: ComplaintStatus | None = Query(default=None, alias="status"), category: str | None = None, search: str | None = Query(default=None, max_length=120), limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Complaint).options(selectinload(Complaint.assignments).selectinload(Assignment.worker)).order_by(Complaint.created_at.desc()).limit(limit).offset(offset)
    if status_filter:
        stmt = stmt.where(Complaint.status == status_filter)
    if category:
        stmt = stmt.where(Complaint.category == category)
    if search:
        stmt = stmt.where(Complaint.title.ilike(f"%{search}%") | Complaint.address.ilike(f"%{search}%") | Complaint.public_id.ilike(f"%{search}%"))
    if user.role == UserRole.CITIZEN:
        stmt = stmt.where(Complaint.reporter_id == user.id)
    elif user.role == UserRole.FIELD_WORKER:
        stmt = stmt.join(Assignment).join(FieldWorker).where(FieldWorker.user_id == user.id)
    elif user.role == UserRole.DEPARTMENT_ADMIN:
        allowed = accessible_jurisdiction_ids(db, user)
        stmt = stmt.where(Complaint.jurisdiction_id.in_(allowed)) if allowed else stmt.where(False)
    return list(db.scalars(stmt).unique())


@router.get("/{complaint_id}", response_model=ComplaintRead)
def get_complaint(complaint_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    complaint = _complaint_or_404(db, complaint_id)
    if not _can_read(db, user, complaint):
        raise HTTPException(status_code=403, detail="You cannot access this complaint")
    return complaint


@router.get("/{complaint_id}/images", response_model=list[ImageRead])
def list_images(complaint_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    complaint = _complaint_or_404(db, complaint_id)
    if not _can_read(db, user, complaint):
        raise HTTPException(status_code=403, detail="You cannot access this complaint")
    return complaint.images


@router.get("/{complaint_id}/images/{image_id}/file")
def download_image(complaint_id: uuid.UUID, image_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    complaint = _complaint_or_404(db, complaint_id)
    if not _can_read(db, user, complaint):
        raise HTTPException(status_code=403, detail="You cannot access this complaint image")
    image = db.get(ComplaintImage, image_id)
    if not image or image.complaint_id != complaint.id:
        raise HTTPException(status_code=404, detail="Complaint image not found")
    path = (Path(settings.upload_dir) / image.storage_key).resolve()
    root = Path(settings.upload_dir).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Image file is unavailable")
    return FileResponse(path, media_type=image.content_type, filename=image.original_filename, content_disposition_type="attachment", headers={"X-Content-Type-Options":"nosniff", "Cache-Control":"private, no-store"})


@router.post("/{complaint_id}/images", response_model=ImageRead, status_code=201)
async def upload_image(complaint_id: uuid.UUID, request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    complaint = _complaint_or_404(db, complaint_id)
    if not _can_read(db, user, complaint):
        raise HTTPException(status_code=403, detail="You cannot add an image to this complaint")
    if complaint.status in (ComplaintStatus.RESOLVED, ComplaintStatus.REJECTED):
        raise HTTPException(status_code=409, detail="Images cannot be added to a closed complaint")
    content = await file.read(settings.max_upload_size_bytes + 1)
    if not content or len(content) > settings.max_upload_size_bytes:
        raise HTTPException(status_code=413, detail="Image is empty or exceeds the upload limit")
    content, content_type, ext = validate_and_normalize_image(content, file.content_type)
    # The decoded bytes, not the user supplied name, determine the extension.
    # Keep a sanitized stem for usability while canonicalizing the suffix.
    source_name = Path(file.filename or "upload").name
    safe_stem = re.sub(r"[^A-Za-z0-9_-]", "_", Path(source_name).stem)[:180].strip("._-") or "image"
    safe_name = f"{safe_stem}{ext}"
    storage_key = f"{complaint.public_id}/{uuid.uuid4().hex}{ext}"
    root = Path(settings.upload_dir).resolve()
    path = (root / storage_key).resolve()
    if root not in path.parents:
        raise HTTPException(status_code=500, detail="Private image storage is unavailable")
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != "nt":
            os.chmod(path.parent, 0o700)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        descriptor = os.open(path, flags, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(descriptor, "wb") as output:
            output.write(content)
    except OSError:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise HTTPException(status_code=503, detail="Private image storage is unavailable") from None
    image = ComplaintImage(complaint_id=complaint.id, uploaded_by_id=user.id, storage_key=storage_key, original_filename=safe_name, content_type=content_type, size_bytes=len(content))
    db.add(image)
    record_audit(db, request, user, "complaint.image_uploaded", "complaint_image", str(image.id), {"complaint_id": str(complaint.id), "size_bytes": len(content)})
    try:
        db.commit()
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=503, detail="Image metadata could not be saved") from None
    db.refresh(image)
    try:
        quality = assess_image_quality(content)
    except Exception:
        quality = ImageQualityRead(assessment_available=False, is_usable=None, quality_score=None, blur_score=None, brightness_score=None, contrast_score=None, image_width=None, image_height=None, warnings=["Image quality assessment is unavailable."], suggested_action="The image upload is accepted; retry assessment when the service is available.")
    return ImageRead.model_validate(image).model_copy(update={"quality_assessment": quality})


@router.post("/{complaint_id}/assignments", status_code=201)
def assign_worker(complaint_id: uuid.UUID, payload: AssignmentCreate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    complaint = _complaint_or_404(db, complaint_id)
    ensure_jurisdiction(db, admin, complaint.jurisdiction_id)
    if complaint.status in (ComplaintStatus.RESOLVED, ComplaintStatus.REJECTED):
        raise HTTPException(status_code=409, detail="Closed complaints cannot be assigned")
    worker = db.scalar(select(FieldWorker).options(selectinload(FieldWorker.user)).where(FieldWorker.id == payload.field_worker_id))
    if not worker:
        raise HTTPException(status_code=404, detail="Field worker not found")
    ensure_jurisdiction(db, worker.user, complaint.jurisdiction_id)
    assignment = Assignment(complaint_id=complaint.id, jurisdiction_id=complaint.jurisdiction_id, field_worker_id=worker.id, field_worker_user_id=worker.user_id, assigned_by_id=admin.id, notes=payload.notes)
    complaint.status = ComplaintStatus.ASSIGNED
    db.add(assignment)
    db.add(Notification(user_id=worker.user_id, complaint_id=complaint.id, title="New complaint assigned", message=f"{complaint.public_id}: {complaint.title}"))
    db.add(Notification(user_id=complaint.reporter_id, complaint_id=complaint.id, title="Field worker assigned", message=f"A field team has been assigned to {complaint.public_id}."))
    record_audit(db, request, admin, "complaint.assigned", "complaint", str(complaint.id), {"worker_id": str(worker.id)})
    db.commit()
    return {"assignment_id": str(assignment.id), "complaint_id": str(complaint.id), "field_worker_id": str(worker.id), "status": complaint.status.value}


@router.patch("/{complaint_id}/status", response_model=ComplaintRead)
def update_status(complaint_id: uuid.UUID, payload: ComplaintStatusUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    complaint = _complaint_or_404(db, complaint_id)
    if user.role in (UserRole.CITIZEN, UserRole.FIELD_WORKER) and not _can_read(db, user, complaint):
        raise HTTPException(status_code=403, detail="You cannot update this complaint")
    if user.role == UserRole.CITIZEN:
        raise HTTPException(status_code=403, detail="Citizens cannot change complaint status")
    if user.role == UserRole.DEPARTMENT_ADMIN:
        ensure_jurisdiction(db, user, complaint.jurisdiction_id)
    if user.role == UserRole.FIELD_WORKER and payload.status not in (ComplaintStatus.IN_PROGRESS, ComplaintStatus.RESOLVED):
        raise HTTPException(status_code=403, detail="Field workers may start or resolve their assigned complaints")
    allowed = {
        ComplaintStatus.SUBMITTED: {ComplaintStatus.UNDER_REVIEW, ComplaintStatus.REJECTED},
        ComplaintStatus.UNDER_REVIEW: {ComplaintStatus.ASSIGNED, ComplaintStatus.REJECTED},
        ComplaintStatus.ASSIGNED: {ComplaintStatus.IN_PROGRESS, ComplaintStatus.REJECTED},
        ComplaintStatus.IN_PROGRESS: {ComplaintStatus.RESOLVED},
        ComplaintStatus.RESOLVED: set(),
        ComplaintStatus.REJECTED: set(),
    }
    if payload.status not in allowed[complaint.status]:
        raise HTTPException(status_code=409, detail=f"Cannot transition from {complaint.status.value} to {payload.status.value}")
    if payload.status == ComplaintStatus.RESOLVED and (not payload.notes or len(payload.notes.strip()) < 10):
        raise HTTPException(status_code=422, detail="Resolution notes of at least 10 characters are required")
    previous = complaint.status
    complaint.status = payload.status
    if payload.notes:
        complaint.resolution_notes = payload.notes
    if payload.status == ComplaintStatus.RESOLVED:
        complaint.resolved_at = datetime.now(timezone.utc)
        for assignment in complaint.assignments:
            if assignment.completed_at is None:
                assignment.completed_at = complaint.resolved_at
    db.add(Notification(user_id=complaint.reporter_id, complaint_id=complaint.id, title="Complaint status updated", message=f"{complaint.public_id} is now {payload.status.value.replace('_', ' ')}."))
    record_audit(db, request, user, "complaint.status_changed", "complaint", str(complaint.id), {"from": previous.value, "to": payload.status.value})
    db.commit()
    db.refresh(complaint)
    return complaint
