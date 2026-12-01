from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import accessible_jurisdiction_ids, ensure_jurisdiction, get_current_user, require_roles
from app.db import get_db
from app.models.entities import Assignment, Department, DepartmentJurisdiction, FieldWorker, InfrastructureAsset, Jurisdiction, MaintenanceRecord, User, UserJurisdiction, UserRole, WaterQualityRecord
from app.schemas.jurisdictions import DepartmentCreate, DepartmentRead, DepartmentUpdate, InfrastructureAssetCreate, InfrastructureAssetRead, InfrastructureAssetUpdate, JurisdictionCreate, JurisdictionMembershipUpdate, JurisdictionRead, JurisdictionUpdate
from app.services.audit import record_audit

router = APIRouter(prefix="/admin", tags=["Jurisdictions and infrastructure"])
_EXPECTED_PARENT = {"state": None, "district": "state", "municipality": "district", "ward": "municipality"}


def _asset_read(asset: InfrastructureAsset) -> InfrastructureAssetRead:
    return InfrastructureAssetRead.model_validate(asset, from_attributes=True)


@router.get("/jurisdictions", response_model=list[JurisdictionRead])
def list_jurisdictions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    allowed = accessible_jurisdiction_ids(db, user)
    stmt = select(Jurisdiction).where(Jurisdiction.is_active.is_(True)).order_by(Jurisdiction.level, Jurisdiction.name)
    if allowed is not None:
        stmt = stmt.where(Jurisdiction.id.in_(allowed)) if allowed else stmt.where(False)
    return list(db.scalars(stmt))


@router.post("/jurisdictions", response_model=JurisdictionRead, status_code=201)
def create_jurisdiction(payload: JurisdictionCreate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.SUPER_ADMIN))):
    if payload.level == "state" and payload.parent_id is not None:
        raise HTTPException(status_code=422, detail="A state jurisdiction cannot have a parent")
    if payload.level != "state":
        parent = db.get(Jurisdiction, payload.parent_id) if payload.parent_id else None
        if not parent or not parent.is_active or parent.level != _EXPECTED_PARENT[payload.level]:
            raise HTTPException(status_code=422, detail=f"A {payload.level} must have an active {_EXPECTED_PARENT[payload.level]} parent")
    jurisdiction = Jurisdiction(code=payload.code.strip().lower(), name=payload.name.strip(), level=payload.level, parent_id=payload.parent_id)
    db.add(jurisdiction)
    try:
        db.flush()
        record_audit(db, request, admin, "jurisdiction.created", "jurisdiction", str(jurisdiction.id), {"code": jurisdiction.code, "level": jurisdiction.level})
        db.commit()
        db.refresh(jurisdiction)
        return jurisdiction
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Jurisdiction code or sibling name is already registered") from None


@router.patch("/jurisdictions/{jurisdiction_id}", response_model=JurisdictionRead)
def update_jurisdiction(jurisdiction_id: UUID, payload: JurisdictionUpdate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.SUPER_ADMIN))):
    jurisdiction = db.get(Jurisdiction, jurisdiction_id)
    if not jurisdiction:
        raise HTTPException(status_code=404, detail="Jurisdiction not found")
    values = payload.model_dump(exclude_unset=True)
    if "parent_id" in values:
        parent_id = values["parent_id"]
        if jurisdiction.level == "state" and parent_id is not None:
            raise HTTPException(status_code=422, detail="A state jurisdiction cannot have a parent")
        if jurisdiction.level != "state":
            parent = db.get(Jurisdiction, parent_id) if parent_id else None
            if not parent or not parent.is_active or parent.level != _EXPECTED_PARENT.get(jurisdiction.level):
                raise HTTPException(status_code=422, detail="Parent does not match the jurisdiction hierarchy")
        parent_id_cursor = parent_id
        while parent_id_cursor:
            if parent_id_cursor == jurisdiction.id:
                raise HTTPException(status_code=422, detail="Jurisdiction hierarchy cannot contain a cycle")
            parent_id_cursor = db.scalar(select(Jurisdiction.parent_id).where(Jurisdiction.id == parent_id_cursor))
    if values.get("is_active") is False and db.scalar(select(Jurisdiction.id).where(Jurisdiction.parent_id == jurisdiction.id, Jurisdiction.is_active.is_(True)).limit(1)):
        raise HTTPException(status_code=409, detail="Deactivate active child jurisdictions before deactivating this parent")
    if "name" in values:
        jurisdiction.name = values["name"].strip()
    if "parent_id" in values:
        jurisdiction.parent_id = values["parent_id"]
    if "is_active" in values:
        jurisdiction.is_active = values["is_active"]
    record_audit(db, request, admin, "jurisdiction.updated", "jurisdiction", str(jurisdiction.id), values)
    db.commit()
    db.refresh(jurisdiction)
    return jurisdiction


@router.get("/departments", response_model=list[DepartmentRead])
def list_departments(db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    stmt = select(Department).where(Department.is_active.is_(True)).order_by(Department.name)
    if user.role == UserRole.SUPER_ADMIN:
        departments = list(db.scalars(stmt))
    elif user.department_id:
        departments = list(db.scalars(stmt.where(Department.id == user.department_id)))
    else:
        return []
    return [DepartmentRead(id=department.id, code=department.code, name=department.name, is_active=department.is_active, jurisdiction_ids=[link.jurisdiction_id for link in department.jurisdiction_links]) for department in departments]


@router.post("/departments", response_model=DepartmentRead, status_code=201)
def create_department(payload: DepartmentCreate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.SUPER_ADMIN))):
    ids = set(payload.jurisdiction_ids)
    active = set(db.scalars(select(Jurisdiction.id).where(Jurisdiction.id.in_(ids), Jurisdiction.is_active.is_(True))).all())
    if active != ids:
        raise HTTPException(status_code=422, detail="Every department jurisdiction must exist and be active")
    department = Department(code=payload.code.strip().lower(), name=payload.name.strip())
    department.jurisdiction_links = [DepartmentJurisdiction(jurisdiction_id=jurisdiction_id) for jurisdiction_id in ids]
    db.add(department)
    try:
        db.flush()
        record_audit(db, request, admin, "department.created", "department", str(department.id), {"code": department.code, "jurisdiction_count": len(ids)})
        db.commit()
        db.refresh(department)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Department code or name is already registered") from None
    return DepartmentRead(id=department.id, code=department.code, name=department.name, is_active=department.is_active, jurisdiction_ids=sorted(ids, key=str))


@router.patch("/departments/{department_id}", response_model=DepartmentRead)
def update_department(department_id: UUID, payload: DepartmentUpdate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.SUPER_ADMIN))):
    department = db.get(Department, department_id)
    if not department:
        raise HTTPException(status_code=404, detail="Department not found")
    values = payload.model_dump(exclude_unset=True)
    ids = set(values.pop("jurisdiction_ids", [link.jurisdiction_id for link in department.jurisdiction_links]))
    active = set(db.scalars(select(Jurisdiction.id).where(Jurisdiction.id.in_(ids), Jurisdiction.is_active.is_(True))).all())
    if active != ids:
        raise HTTPException(status_code=422, detail="Every department jurisdiction must exist and be active")
    for key, value in values.items():
        setattr(department, key, value)
    if "jurisdiction_ids" in payload.model_fields_set:
        department.jurisdiction_links.clear()
        db.flush()
        department.jurisdiction_links.extend(DepartmentJurisdiction(jurisdiction_id=jurisdiction_id) for jurisdiction_id in ids)
    record_audit(db, request, admin, "department.updated", "department", str(department.id), {"updated_fields": list(payload.model_fields_set)})
    db.commit()
    db.refresh(department)
    return DepartmentRead(id=department.id, code=department.code, name=department.name, is_active=department.is_active, jurisdiction_ids=sorted(ids, key=str))


@router.put("/users/{user_id}/jurisdictions", status_code=204)
def replace_user_jurisdictions(user_id: UUID, payload: JurisdictionMembershipUpdate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.SUPER_ADMIN))):
    target = db.get(User, user_id)
    if not target or target.role not in (UserRole.DEPARTMENT_ADMIN, UserRole.FIELD_WORKER):
        raise HTTPException(status_code=404, detail="Department administrator or field worker not found")
    ids = set(payload.jurisdiction_ids)
    if payload.primary_jurisdiction_id not in ids:
        raise HTTPException(status_code=422, detail="The primary jurisdiction must be included in jurisdiction_ids")
    active = set(db.scalars(select(Jurisdiction.id).where(Jurisdiction.id.in_(ids), Jurisdiction.is_active.is_(True))).all())
    if active != ids:
        raise HTTPException(status_code=422, detail="Every assigned jurisdiction must exist and be active")
    if target.role == UserRole.DEPARTMENT_ADMIN:
        linked = set(db.scalars(select(DepartmentJurisdiction.jurisdiction_id).where(DepartmentJurisdiction.department_id == target.department_id, DepartmentJurisdiction.jurisdiction_id.in_(ids))).all())
        if target.department_id is None or linked != ids:
            raise HTTPException(status_code=422, detail="Department administrators can only receive jurisdictions linked to their department")
    if target.role == UserRole.FIELD_WORKER and db.scalar(select(Assignment.id).join(FieldWorker).where(FieldWorker.user_id == target.id, Assignment.jurisdiction_id.not_in(ids)).limit(1)):
        raise HTTPException(status_code=409, detail="A worker's jurisdiction cannot be removed while assignments reference it")
    current_memberships = {membership.jurisdiction_id: membership for membership in target.jurisdiction_memberships}
    for jurisdiction_id, membership in current_memberships.items():
        if jurisdiction_id not in ids:
            db.delete(membership)
        else:
            membership.is_primary = jurisdiction_id == payload.primary_jurisdiction_id
    target.jurisdiction = db.get(Jurisdiction, payload.primary_jurisdiction_id).name
    for jurisdiction_id in ids - current_memberships.keys():
        target.jurisdiction_memberships.append(UserJurisdiction(jurisdiction_id=jurisdiction_id, assigned_by_id=admin.id, is_primary=jurisdiction_id == payload.primary_jurisdiction_id))
    record_audit(db, request, admin, "user.jurisdictions_replaced", "user", str(target.id), {"jurisdiction_ids": [str(value) for value in ids]})
    db.commit()


@router.get("/assets", response_model=list[InfrastructureAssetRead])
def list_assets(jurisdiction_id: UUID | None = Query(default=None), limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    allowed = accessible_jurisdiction_ids(db, admin)
    stmt = select(InfrastructureAsset).order_by(InfrastructureAsset.asset_code).limit(limit).offset(offset)
    if jurisdiction_id:
        ensure_jurisdiction(db, admin, jurisdiction_id)
        stmt = stmt.where(InfrastructureAsset.jurisdiction_id == jurisdiction_id)
    elif allowed is not None:
        stmt = stmt.where(InfrastructureAsset.jurisdiction_id.in_(allowed)) if allowed else stmt.where(False)
    return [_asset_read(asset) for asset in db.scalars(stmt)]


@router.post("/assets", response_model=InfrastructureAssetRead, status_code=201)
def create_asset(payload: InfrastructureAssetCreate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    ensure_jurisdiction(db, admin, payload.jurisdiction_id)
    jurisdiction = db.get(Jurisdiction, payload.jurisdiction_id)
    asset = InfrastructureAsset(**payload.model_dump(exclude={"jurisdiction_id"}), jurisdiction_id=jurisdiction.id, jurisdiction=jurisdiction.name, location_geom=f"POINT({payload.longitude} {payload.latitude})" if payload.latitude is not None else None)
    db.add(asset)
    try:
        db.flush()
        record_audit(db, request, admin, "infrastructure_asset.created", "infrastructure_asset", str(asset.id), {"asset_code": asset.asset_code, "jurisdiction_id": str(asset.jurisdiction_id)})
        db.commit()
        db.refresh(asset)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Asset code is already registered") from None
    return _asset_read(asset)


@router.patch("/assets/{asset_id}", response_model=InfrastructureAssetRead)
def update_asset(asset_id: UUID, payload: InfrastructureAssetUpdate, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    asset = db.get(InfrastructureAsset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Infrastructure asset not found")
    ensure_jurisdiction(db, admin, asset.jurisdiction_id)
    values = payload.model_dump(exclude_unset=True)
    target_id = values.get("jurisdiction_id", asset.jurisdiction_id)
    ensure_jurisdiction(db, admin, target_id)
    if target_id != asset.jurisdiction_id and (db.scalar(select(WaterQualityRecord.id).where(WaterQualityRecord.asset_id == asset.id).limit(1)) or db.scalar(select(MaintenanceRecord.id).where(MaintenanceRecord.asset_id == asset.id).limit(1))):
        raise HTTPException(status_code=409, detail="An asset with inspection history cannot be moved; create a replacement asset instead")
    jurisdiction = db.get(Jurisdiction, target_id)
    if not jurisdiction or not jurisdiction.is_active:
        raise HTTPException(status_code=422, detail="A valid active jurisdiction is required")
    for key, value in values.items():
        if key != "jurisdiction_id":
            setattr(asset, key, value)
    asset.jurisdiction_id = jurisdiction.id
    asset.jurisdiction = jurisdiction.name
    if "latitude" in values or "longitude" in values:
        asset.location_geom = f"POINT({asset.longitude} {asset.latitude})" if asset.latitude is not None else None
    record_audit(db, request, admin, "infrastructure_asset.updated", "infrastructure_asset", str(asset.id), {"jurisdiction_id": str(asset.jurisdiction_id)})
    db.commit()
    db.refresh(asset)
    return _asset_read(asset)
