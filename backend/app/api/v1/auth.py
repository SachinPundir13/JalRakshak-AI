import hashlib
import hmac
from datetime import datetime, timezone
from uuid import UUID, uuid4

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import settings
from app.core.security import create_access_token, create_refresh_token, hash_password, verify_password
from app.db import get_db
from app.models.entities import Department, DepartmentJurisdiction, Jurisdiction, RefreshTokenSession, User, UserJurisdiction, UserRole
from app.schemas.auth import DepartmentAdminCreate, LoginRequest, RefreshRequest, TokenPair, UserRead, UserRegister
from app.services.audit import record_audit
from app.services.auth_rate_limit import enforce_auth_rate_limit

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def token_pair(user: User, db: Session, family_id: UUID | None = None) -> TokenPair:
    family_id = family_id or uuid4()
    db.execute(delete(RefreshTokenSession).where(RefreshTokenSession.expires_at < datetime.now(timezone.utc)).execution_options(synchronize_session=False))
    refresh, expires_at, jti = create_refresh_token(str(user.id), str(family_id))
    db.add(RefreshTokenSession(jti=jti, family_id=family_id, user_id=user.id, token_hash=_token_hash(refresh), expires_at=expires_at))
    return TokenPair(access_token=create_access_token(str(user.id), str(family_id)), refresh_token=refresh)


def create_citizen(payload: UserRegister, db: Session, request: Request) -> User:
    existing = db.scalar(select(User).where(func.lower(User.email) == payload.email.lower()))
    if existing:
        raise HTTPException(status_code=409, detail="Unable to create an account with the provided details")
    configured_key = settings.default_jurisdiction.strip().casefold()
    jurisdictions = db.scalars(select(Jurisdiction).where(
        (func.lower(func.trim(Jurisdiction.name)) == configured_key) | (func.lower(Jurisdiction.code) == configured_key),
        Jurisdiction.is_active.is_(True),
    )).all()
    if len(jurisdictions) != 1:
        raise HTTPException(status_code=503, detail="Citizen registration jurisdiction is missing or ambiguous; configure DEFAULT_JURISDICTION with a unique active name or code")
    jurisdiction = jurisdictions[0]
    user = User(full_name=payload.full_name.strip(), email=payload.email.lower(), phone=payload.phone, password_hash=hash_password(payload.password), role=UserRole.CITIZEN, jurisdiction=jurisdiction.name)
    db.add(user)
    try:
        db.flush()
        db.add(UserJurisdiction(user_id=user.id, jurisdiction_id=jurisdiction.id, is_primary=True))
        record_audit(db, request, user, "user.registered", "user", str(user.id))
        db.commit()
        db.refresh(user)
        return user
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Unable to create an account with the provided details") from None


@router.post("/register", response_model=UserRead, status_code=201)
def register(payload: UserRegister, request: Request, db: Session = Depends(get_db)):
    """Public self-service registration; public requests always create a citizen role."""
    enforce_auth_rate_limit(db, request, "register", payload.email)
    return create_citizen(payload, db, request)


@router.post("/login", response_model=TokenPair)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    enforce_auth_rate_limit(db, request, "login", payload.email)
    user = db.scalar(select(User).where(func.lower(User.email) == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash) or not user.is_active:
        raise HTTPException(status_code=401, detail="Incorrect email or password", headers={"WWW-Authenticate": "Bearer"})
    record_audit(db, request, user, "auth.login", "user", str(user.id))
    tokens = token_pair(user, db)
    db.commit()
    return tokens


@router.post("/token", response_model=TokenPair, include_in_schema=False)
def oauth_token(form: OAuth2PasswordRequestForm = Depends(), request: Request = None, db: Session = Depends(get_db)):
    return login(LoginRequest(email=form.username, password=form.password), request, db)


@router.post("/refresh", response_model=TokenPair)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        claims = jwt.decode(payload.refresh_token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        if claims.get("type") != "refresh" or not claims.get("jti") or not claims.get("sid"):
            raise ValueError("wrong token type")
        user_id, family_id = UUID(claims["sub"]), UUID(claims["sid"])
        jti = str(claims["jti"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token") from None
    now = datetime.now(timezone.utc)
    session = db.scalar(select(RefreshTokenSession).where(RefreshTokenSession.jti == jti).with_for_update())
    if session is None or session.family_id != family_id or session.user_id != user_id or not hmac.compare_digest(session.token_hash, _token_hash(payload.refresh_token)):
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    if session.revoked_at is not None:
        # A correctly signed, previously consumed refresh token indicates replay.
        # Revoke its entire family; malformed/tampered tokens cannot trigger this.
        db.execute(update(RefreshTokenSession).where(RefreshTokenSession.family_id == family_id, RefreshTokenSession.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc)))
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    # Conditional update provides a one-time consume operation even where the
    # database's SELECT FOR UPDATE implementation is weak (such as SQLite).
    consumed = db.execute(update(RefreshTokenSession).where(
        RefreshTokenSession.jti == jti,
        RefreshTokenSession.revoked_at.is_(None),
    ).values(revoked_at=now)).rowcount
    if consumed != 1:
        db.rollback()
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    rotated = token_pair(user, db, family_id)
    next_claims = jwt.decode(rotated.refresh_token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    db.execute(update(RefreshTokenSession).where(RefreshTokenSession.jti == jti).values(replaced_by_jti=next_claims["jti"]))
    db.commit()
    return rotated


@router.post("/logout", status_code=204)
def logout(payload: RefreshRequest, db: Session = Depends(get_db)):
    """Revoke the refresh-token family and invalidate its access tokens."""
    try:
        claims = jwt.decode(payload.refresh_token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        if claims.get("type") != "refresh" or not claims.get("sid") or not claims.get("jti"):
            return Response(status_code=204)
        family_id, jti = UUID(claims["sid"]), str(claims["jti"])
    except (jwt.PyJWTError, ValueError, KeyError):
        return Response(status_code=204)
    token_session = db.get(RefreshTokenSession, jti)
    if token_session and token_session.family_id == family_id and hmac.compare_digest(token_session.token_hash, _token_hash(payload.refresh_token)):
        db.execute(update(RefreshTokenSession).where(
            RefreshTokenSession.family_id == family_id,
            RefreshTokenSession.revoked_at.is_(None),
        ).values(revoked_at=datetime.now(timezone.utc)))
        db.commit()
    return Response(status_code=204)


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/provision-user", response_model=UserRead, status_code=201)
def provision_user(payload: DepartmentAdminCreate, role: UserRole, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN))):
    if admin.role != UserRole.SUPER_ADMIN or role != UserRole.DEPARTMENT_ADMIN:
        raise HTTPException(status_code=403, detail="Use the dedicated field-worker workflow or super-admin bootstrap")
    if payload.department_id is None or not payload.jurisdiction_ids:
        raise HTTPException(status_code=422, detail="A department and at least one jurisdiction assignment are required")
    department = db.get(Department, payload.department_id)
    if not department or not department.is_active:
        raise HTTPException(status_code=404, detail="Department not found or inactive")
    jurisdiction_ids = set(payload.jurisdiction_ids)
    linked_ids = set(db.scalars(select(DepartmentJurisdiction.jurisdiction_id).where(DepartmentJurisdiction.department_id == department.id, DepartmentJurisdiction.jurisdiction_id.in_(jurisdiction_ids))).all())
    active_ids = set(db.scalars(select(Jurisdiction.id).where(Jurisdiction.id.in_(jurisdiction_ids), Jurisdiction.is_active.is_(True))).all())
    if linked_ids != jurisdiction_ids or active_ids != jurisdiction_ids:
        raise HTTPException(status_code=422, detail="All assigned jurisdictions must be active and linked to the department")
    primary = payload.jurisdiction_ids[0]
    primary_jurisdiction = db.get(Jurisdiction, primary)
    target = User(full_name=payload.full_name.strip(), email=payload.email.lower(), phone=payload.phone, password_hash=hash_password(payload.password), role=role, department=department.name, department_id=department.id, jurisdiction=primary_jurisdiction.name, is_verified=True)
    db.add(target)
    try:
        db.flush()
        db.add_all([UserJurisdiction(user_id=target.id, jurisdiction_id=jurisdiction_id, assigned_by_id=admin.id, is_primary=jurisdiction_id == primary) for jurisdiction_id in jurisdiction_ids])
        record_audit(db, request, admin, "user.provisioned", "user", str(target.id), {"role": role.value})
        db.commit()
        db.refresh(target)
        return target
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email or phone already exists") from None
