from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import accessible_jurisdiction_ids, ensure_jurisdiction, get_current_user, require_roles
from app.db import get_db
from app.models.entities import Complaint, InfrastructureAsset, MaintenanceRecord, Notification, User, UserRole
from app.schemas.quality import MaintenanceCreate, MaintenanceRead
from app.services.audit import record_audit

router = APIRouter(tags=["Field operations and notifications"])


@router.get("/notifications")
def list_notifications(limit: int = Query(default=50, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return list(db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(limit)))


@router.patch("/notifications/{notification_id}/read", status_code=204)
def mark_notification_read(notification_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    notification = db.get(Notification, notification_id)
    if not notification or notification.user_id != user.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    notification.read_at = datetime.now(timezone.utc)
    db.commit()
    return None


@router.post("/maintenance-records", response_model=MaintenanceRead, status_code=201)
def create_maintenance_record(payload: MaintenanceCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.FIELD_WORKER, UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    asset = db.get(InfrastructureAsset, payload.asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Infrastructure asset not found")
    ensure_jurisdiction(db, user, asset.jurisdiction_id)
    if payload.complaint_id:
        complaint = db.get(Complaint, payload.complaint_id)
        if not complaint:
            raise HTTPException(status_code=404, detail="Complaint not found")
        ensure_jurisdiction(db, user, complaint.jurisdiction_id)
        if user.role == UserRole.FIELD_WORKER:
            assigned = any(assignment.worker.user_id == user.id for assignment in complaint.assignments)
            if not assigned:
                raise HTTPException(status_code=403, detail="Field workers may only submit inspections for assigned complaints")
        if complaint.jurisdiction_id != asset.jurisdiction_id:
            raise HTTPException(status_code=422, detail="Inspection asset and complaint must share a jurisdiction")
    record = MaintenanceRecord(performed_by_id=user.id, jurisdiction_id=asset.jurisdiction_id, **payload.model_dump())
    db.add(record)
    db.flush()
    record_audit(db, request, user, "maintenance.created", "maintenance_record", str(record.id), {"asset_id": str(asset.id)})
    db.commit()
    db.refresh(record)
    return record


@router.get("/maintenance-records", response_model=list[MaintenanceRead])
def list_maintenance_records(asset_id: UUID | None = None, limit: int = Query(default=50, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(MaintenanceRecord).join(InfrastructureAsset).order_by(MaintenanceRecord.performed_at.desc()).limit(limit)
    if asset_id:
        stmt = stmt.where(MaintenanceRecord.asset_id == asset_id)
    if user.role == UserRole.CITIZEN:
        raise HTTPException(status_code=403, detail="Maintenance records are restricted to operational staff")
    if user.role == UserRole.FIELD_WORKER:
        stmt = stmt.where(MaintenanceRecord.performed_by_id == user.id)
        allowed = accessible_jurisdiction_ids(db, user)
        stmt = stmt.where(MaintenanceRecord.jurisdiction_id.in_(allowed), InfrastructureAsset.jurisdiction_id.in_(allowed)) if allowed else stmt.where(False)
    elif user.role == UserRole.DEPARTMENT_ADMIN:
        allowed = accessible_jurisdiction_ids(db, user)
        stmt = stmt.where(MaintenanceRecord.jurisdiction_id.in_(allowed), InfrastructureAsset.jurisdiction_id.in_(allowed)) if allowed else stmt.where(False)
    return list(db.scalars(stmt))
