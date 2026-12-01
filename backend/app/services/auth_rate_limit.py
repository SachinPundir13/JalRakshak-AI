"""Shared-database fixed-window limiter for public authentication endpoints.

Counters contain only keyed hashes of the client address/email and can be
atomically incremented by multiple API workers sharing the same database.
"""
import hashlib
import hmac
import math
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import AuthRateLimitBucket


def _key(scope: str, identifier: str, window_start: int) -> str:
    raw = f"auth-limit:{scope}:{identifier.casefold()}:{window_start}".encode()
    return hmac.new(settings.jwt_secret_key.encode(), raw, hashlib.sha256).hexdigest()


def _increment(db: Session, key: str, expires_at: datetime) -> int:
    values = {"key": key, "attempts": 1, "expires_at": expires_at}
    dialect = db.bind.dialect.name
    if dialect == "sqlite":
        statement = sqlite_insert(AuthRateLimitBucket).values(**values).on_conflict_do_update(
            index_elements=[AuthRateLimitBucket.key],
            set_={"attempts": AuthRateLimitBucket.attempts + 1},
        )
    elif dialect == "postgresql":
        statement = pg_insert(AuthRateLimitBucket).values(**values).on_conflict_do_update(
            index_elements=[AuthRateLimitBucket.key],
            set_={"attempts": AuthRateLimitBucket.attempts + 1},
        )
    else:
        raise RuntimeError("Authentication rate limiting requires PostgreSQL or SQLite")
    return db.execute(statement.returning(AuthRateLimitBucket.attempts)).scalar_one()


def enforce_auth_rate_limit(db: Session, request: Request, endpoint: str, email: str) -> None:
    now_epoch = int(time.time())
    if endpoint == "login":
        window = settings.auth_login_window_seconds
        dimensions = (
            ("ip", request.client.host if request.client else "unknown", settings.auth_login_ip_limit),
            ("email", email.strip().casefold(), settings.auth_login_email_limit),
        )
    elif endpoint == "register":
        window = settings.auth_registration_window_seconds
        dimensions = (
            ("ip", request.client.host if request.client else "unknown", settings.auth_registration_ip_limit),
            ("email", email.strip().casefold(), settings.auth_registration_email_limit),
        )
    else:
        raise ValueError("Unknown authentication rate-limit scope")

    start = now_epoch - now_epoch % window
    expires_at = datetime.fromtimestamp(start + window, timezone.utc)
    db.execute(delete(AuthRateLimitBucket).where(AuthRateLimitBucket.expires_at < datetime.now(timezone.utc)))
    exceeded = False
    for dimension, identifier, limit in dimensions:
        count = _increment(db, _key(f"{endpoint}:{dimension}", identifier, start), expires_at)
        exceeded |= count > limit
    db.commit()
    if exceeded:
        retry_after = max(1, math.ceil(start + window - time.time()))
        raise HTTPException(
            status_code=429,
            detail="Too many authentication requests. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def enforce_user_rate_limit(db: Session, endpoint: str, user_id: str, *, limit: int, window: int) -> None:
    """Apply a shared DB fixed-window limit to an authenticated expensive action."""
    now_epoch = int(time.time())
    start = now_epoch - now_epoch % window
    expires_at = datetime.fromtimestamp(start + window, timezone.utc)
    db.execute(delete(AuthRateLimitBucket).where(AuthRateLimitBucket.expires_at < datetime.now(timezone.utc)))
    count = _increment(db, _key(f"{endpoint}:user", user_id, start), expires_at)
    db.commit()
    if count > limit:
        retry_after = max(1, math.ceil(start + window - time.time()))
        raise HTTPException(status_code=429, detail="Too many dataset imports. Try again later.",
                            headers={"Retry-After": str(retry_after)})
