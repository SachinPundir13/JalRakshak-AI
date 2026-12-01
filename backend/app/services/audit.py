from fastapi import Request
from sqlalchemy.orm import Session

from app.models.entities import AuditLog, User


def record_audit(db: Session, request: Request, actor: User | None, action: str, entity_type: str, entity_id: str | None = None, details: dict | None = None) -> None:
    db.add(AuditLog(actor_id=actor.id if actor else None, action=action, entity_type=entity_type, entity_id=entity_id, details=details or {}, ip_address=request.client.host if request.client else None))
