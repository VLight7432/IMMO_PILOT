import json

from sqlalchemy.orm import Session

from .models import DomainEvent
from .tenancy import TenantContext


def record_domain_event(
    db: Session,
    context: TenantContext,
    event_type: str,
    aggregate_type: str,
    aggregate_id: int | None = None,
    payload: dict | None = None,
    correlation_id: str | None = None,
) -> None:
    db.add(DomainEvent(
        organization_id=context.organization_id,
        actor_user_id=context.user.id,
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload=json.dumps(payload or {}, ensure_ascii=False, sort_keys=True, default=str),
        correlation_id=correlation_id,
    ))
