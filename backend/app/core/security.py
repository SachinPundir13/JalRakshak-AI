from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt

from app.core.config import settings

def hash_password(password: str) -> str:
    import base64
    import hashlib
    import os

    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt$16384$8$1${base64.urlsafe_b64encode(salt).decode()}${base64.urlsafe_b64encode(digest).decode()}"


def verify_password(password: str, hashed: str) -> bool:
    import base64
    import hashlib
    import hmac

    try:
        scheme, n, r, p, salt, expected = hashed.split("$", 5)
        if scheme != "scrypt":
            return False
        actual = hashlib.scrypt(password.encode("utf-8"), salt=base64.urlsafe_b64decode(salt), n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(actual, base64.urlsafe_b64decode(expected))
    except (ValueError, TypeError):
        return False


def create_token(subject: str, token_type: str, lifetime: timedelta, *, token_id: str | None = None, session_id: str | None = None) -> tuple[str, datetime, str]:
    now = datetime.now(timezone.utc)
    jti = token_id or str(uuid4())
    expires_at = now + lifetime
    payload = {"sub": subject, "type": token_type, "iat": now, "exp": expires_at, "jti": jti}
    if session_id is not None:
        payload["sid"] = session_id
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm), expires_at, jti


def create_access_token(subject: str, session_id: str | None = None) -> str:
    token, _, _ = create_token(subject, "access", timedelta(minutes=settings.access_token_expire_minutes), session_id=session_id)
    return token


def create_refresh_token(subject: str, session_id: str, token_id: str | None = None) -> tuple[str, datetime, str]:
    return create_token(subject, "refresh", timedelta(days=settings.refresh_token_expire_days), token_id=token_id, session_id=session_id)
