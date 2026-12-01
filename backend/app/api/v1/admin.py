from datetime import datetime, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import accessible_jurisdiction_ids, ensure_jurisdiction, require_roles
from app.core.security import hash_password
from app.db import get_db
from app.models.entities import Assignment, Complaint, ComplaintStatus, FieldWorker, InfrastructureAsset, Jurisdiction, Priority, User, UserJurisdiction, UserRole, WaterQualityRecord
from app.schemas.analytics import AnalyticsSummary
from app.schemas.auth import FieldWorkerCreate, FieldWorkerRead, UserRead
from app.services.audit import record_audit

router = APIRouter(prefix="/admin", tags=["Administration and analytics"])
_REPORTING_ZONE = ZoneInfo("Asia/Kolkata")


def _recent_month_window(now: datetime | None = None) -> tuple[list[str], datetime, datetime]:
    """Six calendar months including the current month, grouped in India time."""
    current = (now or datetime.now(timezone.utc)).astimezone(_REPORTING_ZONE)
    first_local = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    year, month = first_local.year, first_local.month
    keys = []
    for _ in range(6):
        keys.append(f"{year:04d}-{month:02d}")
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    keys.reverse()
    start_year, start_month = map(int, keys[0].split("-"))
    start_local = first_local.replace(year=start_year, month=start_month)
    end_local = first_local.replace(year=current.year + (1 if current.month == 12 else 0), month=1 if current.month == 12 else current.month + 1)
    return keys, start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


@router.post("/field-workers", response_model=FieldWorkerRead, status_code=201)
def create_field_worker(payload: FieldWorkerCreate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    allowed = accessible_jurisdiction_ids(db, admin)
    requested = set(payload.jurisdiction_ids)
    if not requested and allowed is not None and len(allowed) == 1:
        requested = set(allowed)
    if not requested:
        raise HTTPException(status_code=422, detail="Assign the worker to one or more jurisdictions")
    if allowed is not None and not requested.issubset(allowed):
        raise HTTPException(status_code=403, detail="Cannot assign a worker outside your authorized jurisdictions")
    jurisdictions = list(db.scalars(select(Jurisdiction).where(Jurisdiction.id.in_(requested), Jurisdiction.is_active.is_(True))).all())
    if {jurisdiction.id for jurisdiction in jurisdictions} != requested:
        raise HTTPException(status_code=422, detail="Every worker jurisdiction must exist and be active")
    primary = next((jurisdiction for jurisdiction in jurisdictions if jurisdiction.id in requested), None)
    user = User(full_name=payload.full_name.strip(), email=payload.email.lower(), phone=payload.phone, password_hash=hash_password(payload.password), role=UserRole.FIELD_WORKER, department_id=admin.department_id, jurisdiction=primary.name if primary else None, is_verified=True)
    db.add(user)
    try:
        db.flush()
        db.add_all([UserJurisdiction(user_id=user.id, jurisdiction_id=jurisdiction.id, assigned_by_id=admin.id, is_primary=jurisdiction.id == primary.id) for jurisdiction in jurisdictions])
        worker = FieldWorker(user_id=user.id, employee_code=payload.employee_code, zone=payload.zone)
        db.add(worker)
        record_audit(db, request, admin, "field_worker.created", "field_worker", payload.employee_code, {"zone": payload.zone})
        db.commit()
        db.refresh(user)
        return {**UserRead.model_validate(user).model_dump(), "field_worker_id": worker.id, "employee_code": worker.employee_code, "zone": worker.zone, "availability": worker.availability}
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email, phone, or employee code is already registered") from None


@router.get("/field-workers", response_model=list[FieldWorkerRead])
def list_field_workers(zone: str | None = None, db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    stmt = select(FieldWorker).join(User).order_by(FieldWorker.employee_code)
    allowed = accessible_jurisdiction_ids(db, admin)
    if allowed is not None:
        stmt = stmt.join(UserJurisdiction, UserJurisdiction.user_id == User.id).where(UserJurisdiction.jurisdiction_id.in_(allowed)).distinct() if allowed else stmt.where(False)
    if zone:
        stmt = stmt.where(FieldWorker.zone == zone)
    workers = db.scalars(stmt).all()
    return [{**UserRead.model_validate(worker.user).model_dump(), "field_worker_id": worker.id, "employee_code": worker.employee_code, "zone": worker.zone, "availability": worker.availability} for worker in workers]


@router.get("/analytics/summary", response_model=AnalyticsSummary)
def analytics_summary(jurisdiction_id: UUID | None = Query(default=None), jurisdiction: str | None = Query(default=None), db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    target_id = jurisdiction_id
    if target_id is None and jurisdiction:
        matches = db.scalars(select(Jurisdiction).where(func.lower(func.trim(Jurisdiction.name)) == jurisdiction.strip().casefold(), Jurisdiction.is_active.is_(True))).all()
        if not matches:
            raise HTTPException(status_code=404, detail="Jurisdiction not found")
        if len(matches) > 1:
            raise HTTPException(status_code=422, detail="Jurisdiction name is ambiguous; supply jurisdiction_id")
        target = matches[0]
        target_id = target.id
    if target_id:
        ensure_jurisdiction(db, user, target_id)
        complaint_filter = [Complaint.jurisdiction_id == target_id]
        asset_filter = [InfrastructureAsset.jurisdiction_id == target_id]
        quality_filter = [WaterQualityRecord.jurisdiction_id == target_id]
    else:
        allowed = accessible_jurisdiction_ids(db, user)
        if allowed is None:
            complaint_filter, asset_filter, quality_filter = [], [], []
        elif allowed:
            complaint_filter = [Complaint.jurisdiction_id.in_(allowed)]
            asset_filter = [InfrastructureAsset.jurisdiction_id.in_(allowed)]
            quality_filter = [WaterQualityRecord.jurisdiction_id.in_(allowed)]
        else:
            complaint_filter = [Complaint.id.is_(None)]
            asset_filter = [InfrastructureAsset.id.is_(None)]
            quality_filter = [WaterQualityRecord.id.is_(None)]
    total = db.scalar(select(func.count(Complaint.id)).where(*complaint_filter)) or 0
    grouped_status = db.execute(select(Complaint.status, func.count(Complaint.id)).where(*complaint_filter).group_by(Complaint.status)).all()
    counts = {status: 0 for status in ComplaintStatus}
    counts.update({status: count for status, count in grouped_status})
    assets = db.scalar(select(func.count(InfrastructureAsset.id)).where(*asset_filter)) or 0
    quality = db.scalar(select(func.count(WaterQualityRecord.id)).where(*quality_filter)) or 0
    resolved = counts[ComplaintStatus.RESOLVED]
    month_keys, trend_start, trend_end = _recent_month_window()
    if db.bind.dialect.name == "postgresql":
        month_expr = func.to_char(func.date_trunc("month", func.timezone("Asia/Kolkata", Complaint.created_at)), "YYYY-MM")
    else:
        month_expr = func.strftime("%Y-%m", func.datetime(Complaint.created_at, "+330 minutes"))
    received_rows = db.execute(select(month_expr, func.count(Complaint.id)).where(*complaint_filter, Complaint.created_at >= trend_start, Complaint.created_at < trend_end).group_by(month_expr)).all()
    if db.bind.dialect.name == "postgresql":
        resolved_month_expr = func.to_char(func.date_trunc("month", func.timezone("Asia/Kolkata", Complaint.resolved_at)), "YYYY-MM")
    else:
        resolved_month_expr = func.strftime("%Y-%m", func.datetime(Complaint.resolved_at, "+330 minutes"))
    resolved_rows = db.execute(select(resolved_month_expr, func.count(Complaint.id)).where(*complaint_filter, Complaint.status == ComplaintStatus.RESOLVED, Complaint.resolved_at >= trend_start, Complaint.resolved_at < trend_end).group_by(resolved_month_expr)).all()
    received_by_month = {key: count or 0 for key, count in received_rows if key}
    resolved_by_month = {key: count or 0 for key, count in resolved_rows if key}
    trends = [{"month": key, "received": received_by_month.get(key, 0), "resolved": resolved_by_month.get(key, 0)} for key in month_keys]
    categories = db.execute(select(Complaint.category, func.count(Complaint.id)).where(*complaint_filter).group_by(Complaint.category).order_by(func.count(Complaint.id).desc())).all()
    if db.bind.dialect.name == "postgresql":
        resolution_duration = func.extract("epoch", Complaint.resolved_at - Complaint.created_at) / 3600.0
    else:
        resolution_duration = (func.julianday(Complaint.resolved_at) - func.julianday(Complaint.created_at)) * 24.0
    avg_resolution = db.scalar(select(func.avg(resolution_duration)).where(*complaint_filter, Complaint.status == ComplaintStatus.RESOLVED, Complaint.resolved_at.is_not(None), Complaint.created_at.is_not(None), Complaint.resolved_at >= Complaint.created_at))
    critical = db.scalar(select(func.count(Complaint.id)).where(*complaint_filter, Complaint.priority == Priority.CRITICAL, Complaint.status.notin_([ComplaintStatus.RESOLVED, ComplaintStatus.REJECTED]))) or 0
    high_priority = db.scalar(select(func.count(Complaint.id)).where(*complaint_filter, Complaint.priority.in_([Priority.HIGH, Priority.CRITICAL]), Complaint.status.notin_([ComplaintStatus.RESOLVED, ComplaintStatus.REJECTED]))) or 0
    assignment_filter = [Assignment.jurisdiction_id == target_id] if target_id else ([Assignment.jurisdiction_id.in_(allowed)] if allowed is not None and allowed else ([Assignment.id.is_(None)] if allowed is not None else []))
    active_assignments = db.scalar(select(func.count(Assignment.id)).join(Complaint, Assignment.complaint_id == Complaint.id).where(*assignment_filter, Complaint.status.in_([ComplaintStatus.ASSIGNED, ComplaintStatus.IN_PROGRESS]))) or 0
    worker_stmt = select(func.count(func.distinct(FieldWorker.id))).join(User, User.id == FieldWorker.user_id).join(Assignment, Assignment.field_worker_id == FieldWorker.id).join(Complaint, Complaint.id == Assignment.complaint_id)
    worker_stmt = worker_stmt.where(*assignment_filter, Complaint.status.in_([ComplaintStatus.ASSIGNED, ComplaintStatus.IN_PROGRESS]))
    active_workers = db.scalar(worker_stmt.where(User.is_active.is_(True))) or 0
    return AnalyticsSummary(total_complaints=total, open_complaints=counts[ComplaintStatus.SUBMITTED] + counts[ComplaintStatus.UNDER_REVIEW], in_progress_complaints=counts[ComplaintStatus.ASSIGNED] + counts[ComplaintStatus.IN_PROGRESS], resolved_complaints=resolved, resolution_rate_percent=round(resolved * 100 / total, 1) if total else 0.0, total_assets=assets, quality_records=quality, critical_complaints=critical, high_priority_complaints=high_priority, average_resolution_hours=round(float(avg_resolution), 1) if avg_resolution is not None else None, active_assignments=active_assignments, active_field_workers=active_workers, monthly_trends=trends, category_distribution=[{"name": name, "count": count} for name, count in categories], status_distribution=[{"name": complaint_status.value, "count": counts[complaint_status]} for complaint_status in ComplaintStatus])
