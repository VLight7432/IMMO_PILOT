from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..config import settings
from ..models import Organization, Subscription
from ..schemas import SubscriptionRead, SubscriptionUpdate
from ..tenancy import TenantContext, get_tenant_context, require_roles

router = APIRouter(prefix="/api/v1/subscriptions", tags=["subscriptions"])


@router.get("/current", response_model=SubscriptionRead)
def current_subscription(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    subscription = db.query(Subscription).filter(Subscription.organization_id == context.organization_id).first()
    if not subscription:
        organization = db.get(Organization, context.organization_id)
        subscription = Subscription(
            organization_id=context.organization_id,
            product=organization.brand,
            plan="free",
            status="trialing",
            current_period_end=date.today() + timedelta(days=14),
        )
        db.add(subscription)
        db.commit()
        db.refresh(subscription)
    return subscription


@router.patch("/current", response_model=SubscriptionRead)
def update_subscription(
    payload: SubscriptionUpdate,
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    if settings.app_env.lower() in {"production", "prod"}:
        raise HTTPException(403, "Les changements d'abonnement doivent être confirmés par Stripe en production.")
    subscription = db.query(Subscription).filter(Subscription.organization_id == context.organization_id).first()
    if not subscription:
        subscription = current_subscription(context, db)
    organization = db.get(Organization, context.organization_id)
    from .billing import OFFER_CATALOG
    valid_plans = {offer["key"] for offer in OFFER_CATALOG if offer["brand"] == organization.brand}
    legacy_plans = {"pro"}
    if payload.plan != "free" and payload.plan not in valid_plans and payload.plan not in legacy_plans:
        raise HTTPException(400, "Ce plan n'est pas disponible pour cette marque.")
    subscription.plan = payload.plan
    subscription.status = "active"
    db.commit()
    db.refresh(subscription)
    return subscription
