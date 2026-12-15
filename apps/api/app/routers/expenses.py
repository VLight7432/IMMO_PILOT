from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import ValidationError
from ..database import get_db
from ..models import Expense, Property
from ..audit import record_audit
from ..schemas import ExpenseCreate, ExpenseRead, ExpenseUpdate
from ..tenancy import TenantContext, get_tenant_context, require_roles, site_scope

router = APIRouter(prefix="/api/v1/expenses", tags=["expenses"])

@router.get("", response_model=list[ExpenseRead])
def list_expenses(
    property_id: int | None = None,
    category: str | None = None,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    query = db.query(Expense).join(Property).filter(
        Expense.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    )
    if property_id is not None:
        query = query.filter(Expense.property_id == property_id)
    if category:
        query = query.filter(Expense.category == category)
    if start_date:
        query = query.filter(Expense.expense_date >= start_date)
    if end_date:
        query = query.filter(Expense.expense_date <= end_date)
    return query.order_by(Expense.expense_date.desc()).offset(offset).limit(limit).all()

@router.post("", response_model=ExpenseRead, status_code=201)
def create_expense(
    payload: ExpenseCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    property_item = db.query(Property).filter(
        Property.id == payload.property_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not property_item:
        raise HTTPException(404, "Bien immobilier introuvable.")
    item = Expense(**payload.model_dump(), organization_id=context.organization_id)
    db.add(item)
    record_audit(db, context, "create", "expense", details={"category": item.category, "amount": item.amount})
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{expense_id}", response_model=ExpenseRead)
def update_expense(
    expense_id: int,
    payload: ExpenseUpdate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(Expense).join(Property).filter(
        Expense.id == expense_id,
        Expense.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Dépense introuvable.")
    updates = payload.model_dump(exclude_unset=True)
    effective = {
        "property_id": item.property_id,
        "category": item.category,
        "description": item.description,
        "supplier": item.supplier,
        "amount_excl_tax": item.amount_excl_tax,
        "amount": item.amount,
        "currency": item.currency,
        "expense_date": item.expense_date,
        "payment_date": item.payment_date,
        "period_start": item.period_start,
        "period_end": item.period_end,
        "status": item.status,
        "recurring": item.recurring,
        "estimated": item.estimated,
        "capital_component": item.capital_component,
        "interest_component": item.interest_component,
    }
    effective.update(updates)
    try:
        ExpenseCreate.model_validate(effective)
    except ValidationError as exc:
        raise HTTPException(422, detail=exc.errors()) from exc
    for key, value in updates.items():
        setattr(item, key, value.upper() if key == "currency" and isinstance(value, str) else value)
    record_audit(db, context, "update", "expense", item.id)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{expense_id}", status_code=204)
def delete_expense(
    expense_id: int,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(Expense).join(Property).filter(
        Expense.id == expense_id,
        Expense.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Dépense introuvable.")
    record_audit(db, context, "delete", "expense", item.id)
    db.delete(item)
    db.commit()
