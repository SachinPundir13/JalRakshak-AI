import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ai.inspection.taxonomy import BY_ID, CATEGORIES
from app.api.deps import accessible_jurisdiction_ids, ensure_jurisdiction, get_current_user, require_roles
from app.core.config import settings
from app.db import get_db
from app.models.entities import AIInspection, AIInspectionReview, Assignment, Complaint, ComplaintImage, FieldWorker, User, UserRole
from app.schemas.inspection import InspectionAnalytics, InspectionCreateResponse, InspectionQueueItem, InspectionRead, InspectionReviewCreate, InspectionReviewRead
from app.schemas.vision import VisionResult
from app.services.audit import record_audit
from app.services.vision.pipeline import vision_pipeline

router = APIRouter(prefix="/vision", tags=["Computer vision and human inspection"])


@router.get("/status")
def vision_status(user: User = Depends(get_current_user)):
    model_info = vision_pipeline.get_model_info()
    return {
        "mode": "configured_model" if model_info.trained_model_available else "demo",
        "model_configured": bool(settings.vision_model_path),
        "model_available": model_info.trained_model_available,
        "model_type": model_info.model_type,
        "model_name": model_info.model_name,
        "model_version": model_info.model_version,
        "supported_categories": vision_pipeline.get_supported_categories(),
        "taxonomy": [category.__dict__ for category in CATEGORIES],
        "confidence_threshold": settings.vision_confidence_threshold,
        "message": "Configured classifier status." if model_info.trained_model_available else "No trained model is available; requests return no category or confidence prediction.",
    }


@router.post("/analyze", response_model=VisionResult)
async def analyze_photo(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    content = await file.read(settings.max_upload_size_bytes + 1)
    if not content:
        raise HTTPException(status_code=422, detail="An image file is required")
    if len(content) > settings.max_upload_size_bytes:
        raise HTTPException(status_code=413, detail="Image exceeds the configured upload size limit")
    result = vision_pipeline.analyze(content, file.content_type)
    record_audit(db, request, user, "vision.analysis_requested", "image_analysis", str(result.request_id), {"status": result.status, "mode": result.mode, "category": result.predicted_category})
    db.commit()
    return result


def _get_complaint(db: Session, complaint_id: uuid.UUID) -> Complaint:
    complaint = db.get(Complaint, complaint_id)
    if complaint is None:
        raise HTTPException(status_code=404, detail="Complaint not found")
    return complaint


def _authorize_complaint(db: Session, user: User, complaint: Complaint) -> None:
    allowed = False
    if user.role == UserRole.SUPER_ADMIN:
        allowed = True
    elif user.role == UserRole.CITIZEN:
        allowed = complaint.reporter_id == user.id
    elif user.role == UserRole.FIELD_WORKER:
        allowed = db.scalar(select(Assignment.id).join(FieldWorker).where(
            Assignment.complaint_id == complaint.id,
            Assignment.jurisdiction_id == complaint.jurisdiction_id,
            FieldWorker.user_id == user.id,
        ).limit(1)) is not None
    elif user.role == UserRole.DEPARTMENT_ADMIN:
        ensure_jurisdiction(db, user, complaint.jurisdiction_id)
        allowed = True
    if not allowed:
        raise HTTPException(status_code=403, detail="You cannot access this complaint inspection")


def _queue_item(inspection: AIInspection, *, include_reviews: bool) -> InspectionQueueItem:
    prediction_payload = inspection.prediction_payload or {}
    reviews = [InspectionReviewRead.model_validate(item) for item in inspection.reviews] if include_reviews else []
    category = BY_ID.get(inspection.predicted_category or "")
    response_data = InspectionRead.model_validate(inspection).model_dump()
    response_data.update(
        inference_timestamp=prediction_payload.get("inference_timestamp") or inspection.created_at,
        human_review_required=bool(prediction_payload.get("human_review_required", inspection.model_type != "demo")),
    )
    return InspectionQueueItem(
        **response_data,
        public_id=inspection.complaint.public_id,
        complaint_title=inspection.complaint.title,
        category_description=category.description if category else None,
        image_url=f"/complaints/{inspection.complaint_id}/images/{inspection.image_id}/file",
        image_quality=prediction_payload.get("image_quality"),
        reviews=reviews,
    )


@router.post("/complaints/{complaint_id}/images/{image_id}/inspections", response_model=InspectionCreateResponse, status_code=201)
def create_inspection(complaint_id: uuid.UUID, image_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    complaint = _get_complaint(db, complaint_id)
    _authorize_complaint(db, user, complaint)
    if complaint.jurisdiction_id is None:
        raise HTTPException(status_code=409, detail="Complaint has no resolved jurisdiction and cannot enter the inspection workflow")
    image = db.get(ComplaintImage, image_id)
    if image is None or image.complaint_id != complaint.id:
        raise HTTPException(status_code=404, detail="Complaint image not found")
    root = Path(settings.upload_dir).resolve()
    path = (root / image.storage_key).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Complaint image is unavailable")
    try:
        content = path.read_bytes()
    except OSError:
        raise HTTPException(status_code=503, detail="Complaint image could not be loaded for inspection") from None
    prediction = vision_pipeline.analyze(content, image.content_type)
    quality = prediction.image_quality or {"assessment_available": False, "is_usable": None,
        "quality_score": None, "blur_score": None, "brightness_score": None,
        "contrast_score": None, "image_width": prediction.image_width,
        "image_height": prediction.image_height,
        "warnings": ["Image quality assessment is unavailable."], "suggested_action": None}
    inspection = AIInspection(
        complaint_id=complaint.id, image_id=image.id, jurisdiction_id=complaint.jurisdiction_id,
        requested_by_id=user.id, model_type=prediction.model_type, model_name=prediction.model_name,
        model_version=prediction.model_version, predicted_category=prediction.predicted_category,
        confidence=prediction.confidence, alternative_categories=prediction.alternative_categories,
        processing_status="completed", review_status="pending" if prediction.model_type != "demo" else "not_applicable",
        prediction_payload={"status": prediction.status, "threshold": prediction.threshold,
            "explanation": prediction.explanation, "image_width": prediction.image_width,
            "image_height": prediction.image_height, "image_quality": quality,
            "inference_timestamp": prediction.inference_timestamp.isoformat(),
            "human_review_required": prediction.human_review_required},
    )
    db.add(inspection)
    db.flush()
    record_audit(db, request, user, "ai_inspection.created", "ai_inspection", str(inspection.id), {"complaint_id": str(complaint.id), "image_id": str(image.id), "model_type": prediction.model_type})
    db.commit()
    db.refresh(inspection)
    response_data = InspectionRead.model_validate(inspection).model_dump()
    response_data.update(inference_timestamp=prediction.inference_timestamp,
        human_review_required=prediction.human_review_required)
    return InspectionCreateResponse(**response_data, image_quality=quality)


@router.get("/complaints/{complaint_id}/inspections", response_model=list[InspectionQueueItem])
def list_complaint_inspections(complaint_id: uuid.UUID, limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    complaint = _get_complaint(db, complaint_id)
    _authorize_complaint(db, user, complaint)
    rows = db.scalars(select(AIInspection).options(selectinload(AIInspection.complaint), selectinload(AIInspection.reviews)).where(AIInspection.complaint_id == complaint.id).order_by(AIInspection.created_at.desc()).limit(limit).offset(offset)).all()
    include_reviews = user.role in (UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN)
    return [_queue_item(row, include_reviews=include_reviews) for row in rows]


@router.get("/reviews", response_model=list[InspectionQueueItem])
def inspection_review_queue(status_filter: str | None = Query(default="pending", alias="status", pattern="^(pending|confirmed|rejected|uncertain|not_applicable)$"), limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    stmt = select(AIInspection).options(selectinload(AIInspection.complaint), selectinload(AIInspection.reviews)).order_by(AIInspection.created_at.desc()).limit(limit).offset(offset)
    if status_filter:
        stmt = stmt.where(AIInspection.review_status == status_filter)
    if status_filter == "pending":
        stmt = stmt.where(AIInspection.model_type != "demo")
    allowed = accessible_jurisdiction_ids(db, user)
    if allowed is not None:
        stmt = stmt.where(AIInspection.jurisdiction_id.in_(allowed)) if allowed else stmt.where(False)
    return [_queue_item(row, include_reviews=True) for row in db.scalars(stmt).unique().all()]


@router.get("/inspections/{inspection_id}", response_model=InspectionQueueItem)
def get_inspection(inspection_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    inspection = db.scalar(select(AIInspection).options(selectinload(AIInspection.complaint), selectinload(AIInspection.reviews)).where(AIInspection.id == inspection_id))
    if inspection is None:
        raise HTTPException(status_code=404, detail="Inspection not found")
    _authorize_complaint(db, user, inspection.complaint)
    include_reviews = user.role in (UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN)
    return _queue_item(inspection, include_reviews=include_reviews)


@router.post("/inspections/{inspection_id}/reviews", response_model=InspectionReviewRead, status_code=201)
def review_inspection(inspection_id: uuid.UUID, payload: InspectionReviewCreate, request: Request, db: Session = Depends(get_db), reviewer: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    inspection = db.scalar(select(AIInspection).options(selectinload(AIInspection.complaint)).where(AIInspection.id == inspection_id))
    if inspection is None:
        raise HTTPException(status_code=404, detail="Inspection not found")
    ensure_jurisdiction(db, reviewer, inspection.jurisdiction_id)
    review = AIInspectionReview(inspection_id=inspection.id, reviewer_id=reviewer.id, review_status=payload.review_status, confirmed_category=payload.confirmed_category, reviewer_notes=payload.reviewer_notes)
    inspection.review_status = payload.review_status
    db.add(review)
    record_audit(db, request, reviewer, "ai_inspection.reviewed", "ai_inspection", str(inspection.id), {"review_status": payload.review_status, "confirmed_category": payload.confirmed_category})
    db.commit()
    db.refresh(review)
    return review


@router.get("/analytics", response_model=InspectionAnalytics)
def inspection_analytics(db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    allowed = accessible_jurisdiction_ids(db, user)
    filters = [] if allowed is None else [AIInspection.jurisdiction_id.in_(allowed)] if allowed else [AIInspection.id.is_(None)]
    total = db.scalar(select(func.count(AIInspection.id)).where(*filters)) or 0
    review_rows = db.execute(select(AIInspection.review_status, func.count(AIInspection.id)).where(*filters).group_by(AIInspection.review_status)).all()
    type_rows = db.execute(select(AIInspection.model_type, AIInspection.review_status, func.count(AIInspection.id)).where(*filters).group_by(AIInspection.model_type, AIInspection.review_status)).all()
    category_rows = db.execute(select(AIInspection.predicted_category, func.count(AIInspection.id)).where(*filters, AIInspection.predicted_category.is_not(None)).group_by(AIInspection.predicted_category)).all()
    counts = dict(review_rows)
    model_counts = {"demo": 0, "torchscript_classifier": 0}
    for model_type, _review_status, count in type_rows:
        model_counts[model_type] = model_counts.get(model_type, 0) + count
    pending = db.scalar(select(func.count(AIInspection.id)).where(*filters, AIInspection.review_status == "pending", AIInspection.model_type != "demo")) or 0
    return InspectionAnalytics(total_inspections=total, pending_reviews=pending, confirmed_reviews=counts.get("confirmed", 0), rejected_reviews=counts.get("rejected", 0), uncertain_reviews=counts.get("uncertain", 0), demo_inspections=model_counts["demo"], model_inspections=model_counts["torchscript_classifier"], category_distribution=[{"category_id": category, "count": count} for category, count in category_rows], review_distribution_by_model_type=[{"model_type": model_type, "review_status": review_status, "count": count} for model_type, review_status, count in type_rows])
