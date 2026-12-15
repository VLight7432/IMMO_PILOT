from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Contract, Property
from ..schemas import ContractCreate, ContractRead, ContractUpdate
from ..tenancy import TenantContext, get_tenant_context, require_roles, site_scope
from ..audit import record_audit

router = APIRouter(prefix="/api/v1/contracts", tags=["contracts"])


@router.get("", response_model=list[ContractRead])
def list_contracts(
    property_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    expiring_within_days: int | None = Query(default=None, ge=1, le=730),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    query = db.query(Contract).join(Property).filter(
        Contract.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    )
    if property_id is not None:
        query = query.filter(Contract.property_id == property_id)
    if status:
        query = query.filter(Contract.status == status)
    if expiring_within_days is not None:
        query = query.filter(
            Contract.end_date.is_not(None),
            Contract.end_date >= date.today(),
            Contract.end_date <= date.today() + timedelta(days=expiring_within_days),
        )
    return query.order_by(Contract.end_date.asc()).offset(offset).limit(limit).all()


@router.post("", response_model=ContractRead, status_code=201)
def create_contract(
    payload: ContractCreate,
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
    item = Contract(**payload.model_dump(), organization_id=context.organization_id)
    db.add(item)
    record_audit(db, context, "create", "contract", details={"contract_type": item.contract_type, "reference": item.reference})
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{contract_id}", response_model=ContractRead)
def update_contract(
    contract_id: int,
    payload: ContractUpdate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(Contract).join(Property).filter(
        Contract.id == contract_id,
        Contract.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Contrat introuvable.")
    updates = payload.model_dump(exclude_unset=True)
    effective_start = updates.get("start_date", item.start_date)
    effective_end = updates.get("end_date", item.end_date)
    if effective_end and effective_end < effective_start:
        raise HTTPException(422, "La date de fin doit être postérieure au début.")
    for key, value in updates.items():
        setattr(item, key, value.upper() if key == "currency" and isinstance(value, str) else value)
    record_audit(db, context, "update", "contract", item.id)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{contract_id}", status_code=204)
def delete_contract(
    contract_id: int,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(Contract).join(Property).filter(
        Contract.id == contract_id,
        Contract.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Contrat introuvable.")
    record_audit(db, context, "delete", "contract", item.id)
    db.delete(item)
    db.commit()


@router.get("/upcoming", response_model=list[ContractRead])
def upcoming_contracts(
    days: int = Query(default=90, ge=1, le=730),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    limit = date.today() + timedelta(days=days)
    return (
        db.query(Contract).join(Property)
        .filter(
            Contract.organization_id == context.organization_id,
            Property.organization_id == context.organization_id,
            site_scope(context, Property.site_id),
            Contract.end_date.is_not(None),
            Contract.end_date <= limit,
            Contract.status == "active",
        )
        .order_by(Contract.end_date.asc())
        .all()
    )
