"""Create the first super administrator using one-time environment credentials."""
import os

from sqlalchemy import func, select

from app.core.security import hash_password
from app.db import SessionLocal
from app.models.entities import User, UserRole


def main() -> None:
    email = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "")
    full_name = os.environ.get("BOOTSTRAP_ADMIN_NAME", "JalRakshak Super Administrator").strip()
    if not email or len(password) < 16:
        raise SystemExit("Set BOOTSTRAP_ADMIN_EMAIL and a BOOTSTRAP_ADMIN_PASSWORD with at least 16 characters.")
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(func.lower(User.email) == email))
        if existing:
            raise SystemExit("An account with this email already exists; bootstrap made no changes.")
        db.add(User(full_name=full_name, email=email, password_hash=hash_password(password), role=UserRole.SUPER_ADMIN, is_verified=True))
        db.commit()
    print("Super administrator created. Remove bootstrap credentials from the environment.")


if __name__ == "__main__":
    main()
