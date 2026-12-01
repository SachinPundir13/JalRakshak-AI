from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import accessible_jurisdiction_ids, ensure_jurisdiction, get_current_user, require_roles, resolve_jurisdiction
from app.db import get_db
from app.models.entities import InfrastructureAsset, User, UserRole, WaterQualityRecord
from app.schemas.quality import QualityCreate, QualityRead
from app.services.audit import record_audit

router = APIRouter(prefix="/water-quality", tags=["Water quality"])


@router.post("", response_model=QualityRead, status_code=201)
def create_quality_record(payload: QualityCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.FIELD_WORKER, UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    jurisdiction = resolve_jurisdiction(db, user, payload.jurisdiction_id, payload.jurisdiction)
    if payload.asset_id:
        asset = db.get(InfrastructureAsset, payload.asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="Infrastructure asset not found")
        ensure_jurisdiction(db, user, asset.jurisdiction_id)
        if asset.jurisdiction_id != jurisdiction.id:
            raise HTTPException(status_code=422, detail="Record jurisdiction must match the asset jurisdiction")
    values = payload.model_dump(exclude={"jurisdiction", "jurisdiction_id"})
    record = WaterQualityRecord(recorded_by_id=user.id, jurisdiction=jurisdiction.name, jurisdiction_id=jurisdiction.id, **values)
    db.add(record)
    db.flush()
    record_audit(db, request, user, "water_quality.created", "water_quality_record", str(record.id))
    db.commit()
    db.refresh(record)
    return record


@router.get("", response_model=list[QualityRead])
def list_quality_records(jurisdiction_id: UUID | None = None, jurisdiction: str | None = None, limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.FIELD_WORKER, UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    stmt = select(WaterQualityRecord).order_by(WaterQualityRecord.sampled_at.desc()).limit(limit).offset(offset)
    if jurisdiction_id or jurisdiction:
        target = resolve_jurisdiction(db, user, jurisdiction_id, jurisdiction)
        stmt = stmt.where(WaterQualityRecord.jurisdiction_id == target.id)
    elif user.role == UserRole.SUPER_ADMIN:
        pass
    elif user.role == UserRole.FIELD_WORKER:
        allowed = accessible_jurisdiction_ids(db, user)
        stmt = stmt.where(WaterQualityRecord.recorded_by_id == user.id)
        stmt = stmt.where(WaterQualityRecord.jurisdiction_id.in_(allowed)) if allowed else stmt.where(False)
    else:
        allowed = accessible_jurisdiction_ids(db, user)
        stmt = stmt.where(WaterQualityRecord.jurisdiction_id.in_(allowed)) if allowed else stmt.where(False)
    return list(db.scalars(stmt))
