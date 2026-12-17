from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..audit import record_audit
from ..database import get_db
from ..domain_events import record_domain_event
from ..models import Property, StakeholderInteraction
from ..schemas import StakeholderInteractionCreate, StakeholderInteractionRead, StakeholderInteractionUpdate
from ..tenancy import TenantContext, get_tenant_context, require_roles, site_scope

router = APIRouter(prefix="/api/v1/stakeholder-interactions", tags=["stakeholder-interactions"])


def _property(db: Session, context: TenantContext, property_id: int) -> Property:
    item = db.query(Property).filter(
        Property.id == property_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Bien introuvable.")
    return item


@router.get("", response_model=list[StakeholderInteractionRead])
def list_interactions(
    property_id: int | None = Query(default=None, ge=1),
    stakeholder_type: str | None = Query(default=None, pattern=r"^(owner|tenant|insurer|provider)$"),
    status: str | None = Query(default=None, pattern=r"^(open|waiting|resolved|archived)$"),
    limit: int = Query(default=100, ge=1, le=500),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    query = db.query(StakeholderInteraction).join(Property, Property.id == StakeholderInteraction.property_id).filter(
        StakeholderInteraction.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    )
    if property_id:
        query = query.filter(StakeholderInteraction.property_id == property_id)
    if stakeholder_type:
        query = query.filter(StakeholderInteraction.stakeholder_type == stakeholder_type)
    if status:
        query = query.filter(StakeholderInteraction.status == status)
    return query.order_by(StakeholderInteraction.updated_at.desc(), StakeholderInteraction.id.desc()).limit(limit).all()


@router.post("", response_model=StakeholderInteractionRead, status_code=201)
def create_interaction(
    payload: StakeholderInteractionCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _property(db, context, payload.property_id)
    item = StakeholderInteraction(
        organization_id=context.organization_id,
        created_by_user_id=context.user.id,
        **payload.model_dump(),
    )
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "stakeholder_interaction", item.id)
    record_domain_event(
        db, context, "stakeholder_interaction.created", "stakeholder_interaction", item.id,
        {"property_id": item.property_id, "stakeholder_type": item.stakeholder_type, "status": item.status},
    )
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{interaction_id}", response_model=StakeholderInteractionRead)
def update_interaction(
    interaction_id: int,
    payload: StakeholderInteractionUpdate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(StakeholderInteraction).join(Property, Property.id == StakeholderInteraction.property_id).filter(
        StakeholderInteraction.id == interaction_id,
        StakeholderInteraction.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Interaction introuvable.")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return item
    for key, value in changes.items():
        setattr(item, key, value)
    record_audit(db, context, "update", "stakeholder_interaction", item.id, details={"status": item.status})
    db.commit()
    db.refresh(item)
    return item
