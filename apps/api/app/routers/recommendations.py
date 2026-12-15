from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Contract, Expense, Property, Recommendation
from ..schemas import BRANDS, RecommendationRead, RecommendationStatusUpdate
from ..tenancy import TenantContext, get_tenant_context, require_roles, site_scope
from ..audit import record_audit

router = APIRouter(prefix="/api/v1/recommendations", tags=["recommendations"])


def _refresh_recommendations(brand: str, context: TenantContext, db: Session) -> None:
    organization_id = context.organization_id
    properties = db.query(Property).filter(
        Property.brand == brand,
        Property.organization_id == organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    ).all()
    cutoff = date.today() - timedelta(days=365)
    for prop in properties:
        expenses = (
            db.query(Expense)
            .filter(
                Expense.property_id == prop.id,
                Expense.organization_id == organization_id,
                Expense.expense_date >= cutoff,
            )
            .all()
        )
        total = sum((item.amount for item in expenses), Decimal("0"))
        total_float = float(total)
        if prop.surface_m2 and total_float / prop.surface_m2 > 250:
            exists = db.query(Recommendation).filter(
                Recommendation.property_id == prop.id,
                Recommendation.rule == "high_cost_per_m2",
                Recommendation.status == "new",
            ).first()
            if not exists:
                db.add(Recommendation(
                    property_id=prop.id,
                    organization_id=organization_id,
                    brand=brand,
                    title="Examiner le coût au m²",
                    description=f"Le coût annuel estimé de {total_float / prop.surface_m2:.2f} €/m² dépasse le seuil de 250 €/m².",
                    rule="high_cost_per_m2",
                    potential_saving=round(total_float * 0.05, 2),
                    confidence="medium",
                ))
        upcoming = db.query(Contract).filter(
            Contract.property_id == prop.id,
            Contract.organization_id == organization_id,
            Contract.status == "active",
            Contract.end_date.is_not(None),
            Contract.end_date <= date.today() + timedelta(days=90),
        ).first()
        if upcoming:
            exists = db.query(Recommendation).filter(
                Recommendation.property_id == prop.id,
                Recommendation.rule == "contract_expiry",
                Recommendation.status == "new",
            ).first()
            if not exists:
                db.add(Recommendation(
                    property_id=prop.id,
                    organization_id=organization_id,
                    brand=brand,
                    title="Préparer une échéance contractuelle",
                    description=f"Le contrat {upcoming.reference or upcoming.contract_type} arrive à échéance le {upcoming.end_date.isoformat()}.",
                    rule="contract_expiry",
                    confidence="high",
                ))
    db.commit()


@router.get("", response_model=list[RecommendationRead])
def list_recommendations(
    brand: str = Query(default="BUSINESS"),
    refresh: bool = Query(default=True),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    brand = brand.upper()
    if brand not in BRANDS:
        from fastapi import HTTPException
        raise HTTPException(400, "Marque inconnue.")
    if refresh:
        _refresh_recommendations(brand, context, db)
    return db.query(Recommendation).filter(
        Recommendation.brand == brand,
        Recommendation.organization_id == context.organization_id,
    ).order_by(
        Recommendation.generated_at.desc()
    ).offset(offset).limit(limit).all()


@router.patch("/{recommendation_id}", response_model=RecommendationRead)
def update_recommendation_status(
    recommendation_id: int,
    payload: RecommendationStatusUpdate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(Recommendation).join(Property, Recommendation.property_id == Property.id).filter(
        Recommendation.id == recommendation_id,
        Recommendation.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        from fastapi import HTTPException
        raise HTTPException(404, "Recommandation introuvable.")
    item.status = payload.status
    record_audit(db, context, "update_status", "recommendation", item.id,
                 details={"status": payload.status})
    db.commit()
    db.refresh(item)
    return item
