from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import BusinessCost, ExchangeRate
from ..schemas import BusinessCostCreate, BusinessCostRead, BusinessCostSummary, BusinessCostUpdate
from ..audit import record_audit
from ..tenancy import TenantContext, get_tenant_context, require_roles

router = APIRouter(prefix="/api/v1/business", tags=["business"])


@router.get("/costs", response_model=list[BusinessCostRead])
def list_costs(
    activity: str | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    query = db.query(BusinessCost).filter(
        BusinessCost.organization_id == context.organization_id,
    )
    if activity:
        query = query.filter(BusinessCost.activity == activity)
    if start_date:
        query = query.filter(BusinessCost.period_end >= start_date)
    if end_date:
        query = query.filter(BusinessCost.period_start <= end_date)
    return query.order_by(BusinessCost.period_start.desc()).offset(offset).limit(limit).all()


@router.post("/costs", response_model=BusinessCostRead, status_code=201)
def create_cost(
    payload: BusinessCostCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    data = payload.model_dump()
    data["currency"] = payload.currency.upper()
    item = BusinessCost(**data, organization_id=context.organization_id)
    db.add(item)
    record_audit(db, context, "create", "business_cost", details={"activity": item.activity, "amount": item.amount})
    db.commit()
    db.refresh(item)
    return item


@router.patch("/costs/{cost_id}", response_model=BusinessCostRead)
def update_cost(
    cost_id: int,
    payload: BusinessCostUpdate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(BusinessCost).filter(
        BusinessCost.id == cost_id,
        BusinessCost.organization_id == context.organization_id,
    ).first()
    if not item:
        raise HTTPException(404, "Coût d'activité introuvable.")
    updates = payload.model_dump(exclude_unset=True)
    period_start = updates.get("period_start", item.period_start)
    period_end = updates.get("period_end", item.period_end)
    if period_end < period_start:
        raise HTTPException(422, "La période de coût est invalide.")
    for key, value in updates.items():
        setattr(item, key, value.upper() if key == "currency" and isinstance(value, str) else value)
    record_audit(db, context, "update", "business_cost", item.id)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/costs/{cost_id}", status_code=204)
def delete_cost(
    cost_id: int,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(BusinessCost).filter(
        BusinessCost.id == cost_id,
        BusinessCost.organization_id == context.organization_id,
    ).first()
    if not item:
        raise HTTPException(404, "Coût d'activité introuvable.")
    record_audit(db, context, "delete", "business_cost", item.id)
    db.delete(item)
    db.commit()


@router.get("/costs/summary", response_model=BusinessCostSummary)
def costs_summary(
    currency: str = "EUR",
    activity: str | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    target = currency.upper()
    total = Decimal("0")
    employees = 0
    query = db.query(BusinessCost).filter(BusinessCost.organization_id == context.organization_id)
    if activity:
        query = query.filter(BusinessCost.activity == activity)
    if start_date:
        query = query.filter(BusinessCost.period_end >= start_date)
    if end_date:
        query = query.filter(BusinessCost.period_start <= end_date)
    for item in query.all():
        amount = item.amount
        if item.currency != target:
            rate = db.query(ExchangeRate).filter(
                ExchangeRate.organization_id == context.organization_id,
                ExchangeRate.base_currency == item.currency,
                ExchangeRate.quote_currency == target,
                ExchangeRate.effective_date <= item.period_end,
            ).order_by(ExchangeRate.effective_date.desc()).first()
            if not rate:
                continue
            amount *= rate.rate
        total += amount
        employees += item.employee_count
    return BusinessCostSummary(
        currency=target,
        total_amount=round(total, 2),
        total_employees=employees,
        cost_per_employee=round(total / employees, 2) if employees else 0,
    )
