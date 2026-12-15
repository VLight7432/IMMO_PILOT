from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..audit import record_audit
from ..database import get_db
from ..domain_events import record_domain_event
from ..models import BankTransaction, RentCharge, RentPayment
from ..schemas import BankTransactionCreate, BankTransactionRead
from ..tenancy import TenantContext, get_tenant_context, require_roles
from ..time_utils import utcnow

router = APIRouter(prefix="/api/v1/bank-reconciliation", tags=["bank-reconciliation"])


@router.get("/transactions", response_model=list[BankTransactionRead])
def list_transactions(
    status: str | None = Query(default=None, pattern=r"^(unmatched|matched|ignored)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    query = db.query(BankTransaction).filter(BankTransaction.organization_id == context.organization_id)
    if status:
        query = query.filter(BankTransaction.status == status)
    return query.order_by(BankTransaction.booking_date.desc(), BankTransaction.id.desc()).offset(offset).limit(limit).all()


@router.post("/transactions", response_model=BankTransactionRead, status_code=201)
def import_transaction(
    payload: BankTransactionCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = BankTransaction(organization_id=context.organization_id, **payload.model_dump())
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "bank_transaction", item.id)
    record_domain_event(
        db, context, "bank_transaction.imported", "bank_transaction", item.id,
        {"amount": item.amount, "direction": item.direction, "booking_date": item.booking_date.isoformat()},
    )
    db.commit()
    db.refresh(item)
    return item


@router.post("/transactions/{transaction_id}/match/{charge_id}", response_model=BankTransactionRead)
def match_transaction(
    transaction_id: int,
    charge_id: int,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    transaction = db.query(BankTransaction).filter_by(
        id=transaction_id, organization_id=context.organization_id,
    ).first()
    if not transaction:
        raise HTTPException(404, "Opération bancaire introuvable.")
    if transaction.status != "unmatched":
        raise HTTPException(409, "Cette opération bancaire est déjà traitée.")
    if transaction.direction != "credit":
        raise HTTPException(422, "Seules les opérations créditrices peuvent régler un loyer.")
    charge = db.query(RentCharge).filter_by(
        id=charge_id, organization_id=context.organization_id,
    ).first()
    if not charge:
        raise HTTPException(404, "Appel de loyer introuvable.")
    if charge.status == "void":
        raise HTTPException(409, "Cet appel de loyer est annulé.")
    paid = db.query(func.coalesce(func.sum(RentPayment.amount), 0)).filter(
        RentPayment.charge_id == charge.id, RentPayment.status == "confirmed",
    ).scalar() or 0
    remaining = round(charge.total_amount - paid, 2)
    if transaction.amount > remaining:
        raise HTTPException(422, "Le montant bancaire dépasse le solde restant du loyer.")
    db.add(RentPayment(
        organization_id=context.organization_id,
        charge_id=charge.id,
        amount=transaction.amount,
        paid_at=datetime.combine(transaction.booking_date, datetime.min.time()),
        method="bank_transfer",
        reference=transaction.reference or transaction.label,
    ))
    transaction.status = "matched"
    transaction.matched_charge_id = charge.id
    transaction.matched_at = utcnow()
    charge.status = "paid" if transaction.amount == remaining else "partial"
    charge.paid_at = utcnow() if charge.status == "paid" else None
    record_audit(db, context, "match", "bank_transaction", transaction.id, details={"charge_id": charge.id})
    record_domain_event(
        db, context, "bank_transaction.matched", "bank_transaction", transaction.id,
        {"charge_id": charge.id, "amount": transaction.amount, "charge_status": charge.status},
    )
    db.commit()
    db.refresh(transaction)
    return transaction


@router.post("/transactions/{transaction_id}/ignore", response_model=BankTransactionRead)
def ignore_transaction(
    transaction_id: int,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(BankTransaction).filter_by(
        id=transaction_id, organization_id=context.organization_id,
    ).first()
    if not item:
        raise HTTPException(404, "Opération bancaire introuvable.")
    if item.status != "unmatched":
        raise HTTPException(409, "Cette opération bancaire est déjà traitée.")
    item.status = "ignored"
    record_audit(db, context, "ignore", "bank_transaction", item.id)
    db.commit()
    db.refresh(item)
    return item
