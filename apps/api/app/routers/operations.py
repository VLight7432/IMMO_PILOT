from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import EnergyReading, Expense, Lease, Loan, MaintenanceWorkOrder, Membership, Property
from ..schemas import EnergyReadingCreate, EnergyReadingRead, HomeBudgetSummary, LeaseCreate, LeaseRead, LeaseUpdate, LoanCreate, LoanRead, MaintenanceCreate, MaintenanceRead
from ..tenancy import TenantContext, get_tenant_context, require_roles, site_scope
from ..time_utils import utcnow

router = APIRouter(prefix="/api/v1", tags=["operations"])


def _property(db: Session, property_id: int, context: TenantContext) -> Property:
    item = db.query(Property).filter(
        Property.id == property_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Bien immobilier introuvable.")
    return item


def _assigned_user(db: Session, assigned_user_id: int | None, context: TenantContext) -> None:
    if assigned_user_id is None:
        return
    member = db.query(Membership).filter(
        Membership.user_id == assigned_user_id,
        Membership.organization_id == context.organization_id,
        Membership.is_active.is_(True),
    ).first()
    if not member:
        raise HTTPException(422, "Le responsable doit être un membre actif de l'organisation.")


@router.get("/energy", response_model=list[EnergyReadingRead])
def list_energy(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return db.query(EnergyReading).join(Property).filter(
        EnergyReading.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).order_by(EnergyReading.period_start.desc()).offset(offset).limit(limit).all()


@router.post("/energy", response_model=EnergyReadingRead, status_code=201)
def create_energy(
    payload: EnergyReadingCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _property(db, payload.property_id, context)
    data = payload.model_dump()
    data["currency"] = payload.currency.upper()
    item = EnergyReading(**data, organization_id=context.organization_id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/maintenance", response_model=list[MaintenanceRead])
def list_maintenance(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return db.query(MaintenanceWorkOrder).join(Property).filter(
        MaintenanceWorkOrder.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).order_by(MaintenanceWorkOrder.due_date.asc()).offset(offset).limit(limit).all()


@router.post("/maintenance", response_model=MaintenanceRead, status_code=201)
def create_maintenance(
    payload: MaintenanceCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _property(db, payload.property_id, context)
    _assigned_user(db, payload.assigned_user_id, context)
    data = payload.model_dump()
    data["currency"] = payload.currency.upper()
    item = MaintenanceWorkOrder(**data, organization_id=context.organization_id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/maintenance/{work_order_id}", response_model=MaintenanceRead)
def update_maintenance(
    work_order_id: int,
    payload: MaintenanceCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(MaintenanceWorkOrder).join(Property).filter(
        MaintenanceWorkOrder.id == work_order_id,
        MaintenanceWorkOrder.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Intervention introuvable.")
    _assigned_user(db, payload.assigned_user_id, context)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, key, value.upper() if key == "currency" else value)
    if item.status == "completed" and not item.completed_at:
        item.completed_at = utcnow()
    db.commit()
    db.refresh(item)
    return item


@router.get("/home/loans", response_model=list[LoanRead])
def list_loans(context: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return db.query(Loan).join(Property).filter(
        Loan.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).order_by(
        Loan.next_payment_date.asc()
    ).all()


@router.post("/home/loans", response_model=LoanRead, status_code=201)
def create_loan(
    payload: LoanCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _property(db, payload.property_id, context)
    data = payload.model_dump()
    data["currency"] = payload.currency.upper()
    item = Loan(**data, organization_id=context.organization_id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/home/leases", response_model=list[LeaseRead])
def list_leases(context: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return db.query(Lease).join(Property).filter(
        Lease.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).order_by(Lease.start_date.desc()).all()


@router.post("/home/leases", response_model=LeaseRead, status_code=201)
def create_lease(
    payload: LeaseCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _property(db, payload.property_id, context)
    data = payload.model_dump()
    data["currency"] = payload.currency.upper()
    item = Lease(**data, organization_id=context.organization_id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/home/leases/{lease_id}", response_model=LeaseRead)
def update_lease(
    lease_id: int,
    payload: LeaseUpdate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(Lease).join(Property).filter(
        Lease.id == lease_id,
        Lease.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Bail introuvable.")
    updates = payload.model_dump(exclude_unset=True)
    start_date = updates.get("start_date", item.start_date)
    end_date = updates.get("end_date", item.end_date)
    if end_date and end_date < start_date:
        raise HTTPException(422, "La période du bail est invalide.")
    for key, value in updates.items():
        setattr(item, key, value.upper() if key == "currency" and isinstance(value, str) else value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/home/leases/{lease_id}", status_code=204)
def delete_lease(
    lease_id: int,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(Lease).join(Property).filter(
        Lease.id == lease_id,
        Lease.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Bail introuvable.")
    db.delete(item)
    db.commit()


@router.get("/home/budget", response_model=HomeBudgetSummary)
def home_budget(
    currency: str = "EUR",
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    currency = currency.upper()
    expenses = db.query(Expense).join(Property, Property.id == Expense.property_id).filter(
        Expense.organization_id == context.organization_id,
        Expense.currency == currency,
        site_scope(context, Property.site_id),
        Expense.status.notin_({"cancelled", "void"}),
    ).all()
    annual = sum((item.amount for item in expenses), Decimal("0"))
    loans = db.query(Loan).join(Property, Property.id == Loan.property_id).filter(
        Loan.organization_id == context.organization_id,
        Loan.currency == currency,
        site_scope(context, Property.site_id),
    ).all()
    debt = sum((item.monthly_payment for item in loans), Decimal("0"))
    monthly_interest = sum(
        (
            item.outstanding_principal
            * Decimal(str(item.annual_rate))
            / Decimal("100")
            / Decimal("12")
            for item in loans
        ),
        Decimal("0"),
    )
    principal_repayment = max(debt - monthly_interest, Decimal("0"))
    return HomeBudgetSummary(
        monthly_expenses=float((annual / Decimal("12")).quantize(Decimal("0.01"))),
        annual_expenses=float(annual),
        monthly_debt_service=float(debt),
        monthly_interest_cost=float(monthly_interest),
        monthly_principal_repayment=float(principal_repayment),
        outstanding_principal=float(sum((item.outstanding_principal for item in loans), Decimal("0"))),
        currency=currency,
    )
