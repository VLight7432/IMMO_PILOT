from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ExchangeRate, ExpenseCategory
from ..schemas import (
    ExchangeRateCreate, ExchangeRateRead, ExpenseCategoryCreate, ExpenseCategoryRead,
)
from ..tenancy import TenantContext, get_tenant_context, require_roles

router = APIRouter(prefix="/api/v1/finance", tags=["finance"])


@router.get("/categories", response_model=list[ExpenseCategoryRead])
def list_categories(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return db.query(ExpenseCategory).filter(
        ExpenseCategory.organization_id == context.organization_id,
        ExpenseCategory.is_active.is_(True),
    ).order_by(ExpenseCategory.name.asc()).offset(offset).limit(limit).all()


@router.post("/categories", response_model=ExpenseCategoryRead, status_code=201)
def create_category(
    payload: ExpenseCategoryCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    category = ExpenseCategory(organization_id=context.organization_id, name=payload.name.strip())
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.get("/exchange-rates", response_model=list[ExchangeRateRead])
def list_exchange_rates(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return db.query(ExchangeRate).filter(
        ExchangeRate.organization_id == context.organization_id,
    ).order_by(ExchangeRate.effective_date.desc()).offset(offset).limit(limit).all()


@router.post("/exchange-rates", response_model=ExchangeRateRead, status_code=201)
def create_exchange_rate(
    payload: ExchangeRateCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    if payload.base_currency.upper() == payload.quote_currency.upper():
        raise HTTPException(400, "Les devises de conversion doivent être différentes.")
    rate = ExchangeRate(
        organization_id=context.organization_id,
        base_currency=payload.base_currency.upper(),
        quote_currency=payload.quote_currency.upper(),
        rate=payload.rate,
        effective_date=payload.effective_date,
    )
    db.add(rate)
    db.commit()
    db.refresh(rate)
    return rate
