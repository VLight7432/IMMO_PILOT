import json

from sqlalchemy.orm import Session

from .models import AuditLog
from .tenancy import TenantContext


def record_audit(
    db: Session,
    context: TenantContext,
    action: str,
    resource_type: str,
    resource_id: int | None = None,
    details: dict | None = None,
) -> None:
    db.add(AuditLog(
        organization_id=context.organization_id,
        user_id=context.user.id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=json.dumps(details or {}, ensure_ascii=False, default=str),
    ))
