from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import DomainEvent
from ..schemas import DomainEventRead
from ..tenancy import TenantContext, require_roles

router = APIRouter(prefix="/api/v1/domain-events", tags=["domain-events"])


@router.get("", response_model=list[DomainEventRead])
def list_domain_events(
    event_type: str | None = Query(default=None, min_length=1, max_length=100),
    aggregate_type: str | None = Query(default=None, min_length=1, max_length=80),
    aggregate_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    before: datetime | None = None,
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    query = db.query(DomainEvent).filter(DomainEvent.organization_id == context.organization_id)
    if event_type:
        query = query.filter(DomainEvent.event_type == event_type)
    if aggregate_type:
        query = query.filter(DomainEvent.aggregate_type == aggregate_type)
    if aggregate_id:
        query = query.filter(DomainEvent.aggregate_id == aggregate_id)
    if before:
        query = query.filter(DomainEvent.occurred_at < before)
    return query.order_by(DomainEvent.occurred_at.desc(), DomainEvent.id.desc()).limit(limit).all()
