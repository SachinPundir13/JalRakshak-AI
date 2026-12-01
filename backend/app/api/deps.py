from collections.abc import Callable
from datetime import datetime, timezone
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import get_db
from app.models.entities import Department, DepartmentJurisdiction, Jurisdiction, RefreshTokenSession, User, UserJurisdiction, UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.api_v1_prefix}/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_error = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired credentials", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != "access":
            raise credentials_error
        user_id = UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise credentials_error from None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise credentials_error
    session_id = payload.get("sid")
    if session_id is not None:
        try:
            family_id = UUID(session_id)
        except (ValueError, TypeError):
            raise credentials_error from None
        now = datetime.now(timezone.utc)
        active_session = db.scalar(select(RefreshTokenSession.jti).where(
            RefreshTokenSession.family_id == family_id,
            RefreshTokenSession.user_id == user.id,
            RefreshTokenSession.revoked_at.is_(None),
            RefreshTokenSession.expires_at > now,
        ).limit(1))
        if active_session is None:
            raise credentials_error
    return user


def require_roles(*roles: UserRole) -> Callable:
    def guard(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return user

    return guard


def accessible_jurisdiction_ids(db: Session, user: User) -> set[UUID] | None:
    """Return this principal's scopes, including descendants; None means super-admin."""
    if user.role == UserRole.SUPER_ADMIN:
        return None
    direct = set(db.scalars(select(UserJurisdiction.jurisdiction_id).join(Jurisdiction).where(
        UserJurisdiction.user_id == user.id, Jurisdiction.is_active.is_(True)
    )).all())
    # Compatibility for accounts created before membership rows were added; this is
    # a single exact legacy label lookup and can never grant unscoped/global access.
    if not direct and user.jurisdiction:
        matches = db.scalars(select(Jurisdiction.id).where(func.lower(func.trim(Jurisdiction.name)) == " ".join(user.jurisdiction.split()).casefold(), Jurisdiction.is_active.is_(True))).all()
        if len(matches) == 1:
            direct.add(matches[0])
    rows = db.execute(select(Jurisdiction.id, Jurisdiction.parent_id).where(Jurisdiction.is_active.is_(True))).all()
    children: dict[UUID, set[UUID]] = {}
    for jurisdiction_id, parent_id in rows:
        if parent_id is not None:
            children.setdefault(parent_id, set()).add(jurisdiction_id)
    def descendants(roots: set[UUID]) -> set[UUID]:
        result = set(roots)
        pending = list(roots)
        while pending:
            for child_id in children.get(pending.pop(), ()):
                if child_id not in result:
                    result.add(child_id)
                    pending.append(child_id)
        return result

    accessible = descendants(direct)
    # A department administrator must be within both their explicit user
    # membership and their department's jurisdiction mandate. A missing
    # department or department link is fail-closed.
    if user.role == UserRole.DEPARTMENT_ADMIN:
        if user.department_id is None or not db.scalar(select(Department.id).where(Department.id == user.department_id, Department.is_active.is_(True))):
            return set()
        department_roots = set(db.scalars(select(DepartmentJurisdiction.jurisdiction_id).join(Jurisdiction).where(
            DepartmentJurisdiction.department_id == user.department_id, Jurisdiction.is_active.is_(True)
        )).all())
        accessible &= descendants(department_roots)
    return accessible


def ensure_jurisdiction(db: Session, user: User, jurisdiction_id: UUID | None) -> None:
    jurisdiction = db.get(Jurisdiction, jurisdiction_id) if jurisdiction_id is not None else None
    if jurisdiction is None or not jurisdiction.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Resource has no valid jurisdiction")
    if user.role == UserRole.SUPER_ADMIN:
        return
    allowed = accessible_jurisdiction_ids(db, user)
    if jurisdiction_id is None or not allowed or jurisdiction_id not in allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Resource outside your authorized jurisdictions")


def resolve_jurisdiction(db: Session, user: User, jurisdiction_id: UUID | None, legacy_name: str | None = None) -> Jurisdiction:
    jurisdiction = db.get(Jurisdiction, jurisdiction_id) if jurisdiction_id else None
    if jurisdiction is None and legacy_name:
        matches = db.scalars(select(Jurisdiction).where(
            func.lower(func.trim(Jurisdiction.name)) == " ".join(legacy_name.split()).casefold(),
            Jurisdiction.is_active.is_(True),
        )).all()
        if len(matches) > 1:
            raise HTTPException(status_code=422, detail="Jurisdiction name is ambiguous; supply jurisdiction_id")
        jurisdiction = matches[0] if matches else None
    if jurisdiction is None or not jurisdiction.is_active:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A valid active jurisdiction is required")
    ensure_jurisdiction(db, user, jurisdiction.id)
    return jurisdiction


def primary_jurisdiction_id(db: Session, user: User) -> UUID | None:
    membership = db.scalar(select(UserJurisdiction.jurisdiction_id).join(Jurisdiction).where(
        UserJurisdiction.user_id == user.id, UserJurisdiction.is_primary.is_(True), Jurisdiction.is_active.is_(True)
    ).limit(1))
    if membership:
        return membership
    if user.jurisdiction:
        matches = db.scalars(select(Jurisdiction.id).where(func.lower(func.trim(Jurisdiction.name)) == " ".join(user.jurisdiction.split()).casefold(), Jurisdiction.is_active.is_(True))).all()
        return matches[0] if len(matches) == 1 else None
    return None
