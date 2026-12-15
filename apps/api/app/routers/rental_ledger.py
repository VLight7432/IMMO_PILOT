from calendar import monthrange
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..audit import record_audit
from ..database import get_db
from ..time_utils import utcnow
from ..domain_events import record_domain_event
from ..models import Expense, Lease, LeaseRentRevision, Property, RentCharge, RentPayment
from ..schemas import RentChargeCreate, RentChargeRead, RentPaymentCreate, RentPaymentRead
from ..tenancy import TenantContext, get_tenant_context, require_roles, site_scope

router = APIRouter(prefix="/api/v1/rental-ledger", tags=["rental-ledger"])


def _lease(db: Session, context: TenantContext, lease_id: int) -> Lease:
    item = db.query(Lease).join(Property, Property.id == Lease.property_id).filter(
        Lease.id == lease_id,
        Lease.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Bail introuvable.")
    return item


def _paid_amount(db: Session, charge_id: int) -> Decimal:
    return db.query(func.coalesce(func.sum(RentPayment.amount), 0)).filter(
        RentPayment.charge_id == charge_id,
        RentPayment.status == "confirmed",
    ).scalar() or Decimal("0")


@router.get("/charges", response_model=list[RentChargeRead])
def list_charges(
    lease_id: int | None = Query(default=None, ge=1),
    status: str | None = Query(default=None, pattern=r"^(issued|due|partial|paid|overdue|void)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    query = db.query(RentCharge).join(Lease, Lease.id == RentCharge.lease_id).join(
        Property, Property.id == Lease.property_id
    ).filter(
        RentCharge.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    )
    if lease_id:
        query = query.filter(RentCharge.lease_id == lease_id)
    if status:
        query = query.filter(RentCharge.status == status)
    return query.order_by(RentCharge.due_date.desc(), RentCharge.id.desc()).offset(offset).limit(limit).all()


@router.post("/charges", response_model=RentChargeRead, status_code=201)
def create_charge(
    payload: RentChargeCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _lease(db, context, payload.lease_id)
    if payload.period_end < payload.period_start:
        raise HTTPException(422, "La période locative est invalide.")
    duplicate = db.query(RentCharge).filter(
        RentCharge.organization_id == context.organization_id,
        RentCharge.lease_id == payload.lease_id,
        RentCharge.period_start == payload.period_start,
        RentCharge.period_end == payload.period_end,
        RentCharge.status != "void",
    ).first()
    if duplicate:
        raise HTTPException(409, "Un appel de loyer existe déjà pour cette période.")
    item = RentCharge(
        organization_id=context.organization_id,
        total_amount=payload.rent_amount + payload.charges_amount,
        receipt_number=f"QUITT-{context.organization_id}-{utcnow():%Y%m%d%H%M%S}",
        **payload.model_dump(),
    )
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "rent_charge", item.id)
    record_domain_event(
        db, context, "rent_charge.created", "rent_charge", item.id,
        {"lease_id": item.lease_id, "total_amount": item.total_amount, "due_date": item.due_date.isoformat()},
    )
    db.commit()
    db.refresh(item)
    return item


@router.post("/leases/{lease_id}/indexation", response_model=dict[str, object])
def index_lease_rent(
    lease_id: int,
    old_index: Decimal = Query(..., gt=0),
    new_index: Decimal = Query(..., gt=0),
    effective_date: date = Query(...),
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    lease = _lease(db, context, lease_id)
    if effective_date < lease.start_date:
        raise HTTPException(422, "La date d'effet est antérieure au début du bail.")
    previous_rent = lease.monthly_rent
    new_rent = (previous_rent * new_index / old_index).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )
    db.add(LeaseRentRevision(
        organization_id=context.organization_id,
        lease_id=lease.id,
        effective_date=effective_date,
        monthly_rent=new_rent,
        old_index=old_index,
        new_index=new_index,
    ))
    if effective_date <= date.today():
        lease.monthly_rent = new_rent
    record_audit(
        db, context, "update", "lease", lease.id,
        details={"indexation": True, "old_index": old_index, "new_index": new_index, "effective_date": effective_date.isoformat()},
    )
    record_domain_event(
        db, context, "lease.rent_indexed", "lease", lease.id,
        {"previous_rent": previous_rent, "new_rent": new_rent, "old_index": old_index, "new_index": new_index},
    )
    db.commit()
    return {
        "lease_id": lease.id,
        "effective_date": effective_date,
        "old_index": old_index,
        "new_index": new_index,
        "previous_monthly_rent": float(previous_rent),
        "new_monthly_rent": float(new_rent),
        "disclaimer": "Calcul indicatif à vérifier selon le bail, l'indice applicable et la réglementation locale.",
    }


@router.post("/generate", response_model=dict[str, object])
def generate_monthly_charges(
    period_start: date = Query(...),
    due_day: int = Query(default=5, ge=1, le=28),
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    period_end = period_start.replace(day=monthrange(period_start.year, period_start.month)[1])
    due_date = period_start.replace(day=due_day)
    leases = db.query(Lease).join(Property, Property.id == Lease.property_id).filter(
        Lease.organization_id == context.organization_id,
        Lease.status == "active",
        Lease.start_date <= period_end,
        site_scope(context, Property.site_id),
    ).all()
    created: list[RentCharge] = []
    skipped = 0
    for lease in leases:
        if lease.end_date and lease.end_date < period_start:
            continue
        existing = db.query(RentCharge).filter(
            RentCharge.organization_id == context.organization_id,
            RentCharge.lease_id == lease.id,
            RentCharge.period_start == period_start,
            RentCharge.period_end == period_end,
            RentCharge.status != "void",
        ).first()
        if existing:
            skipped += 1
            continue
        revision = db.query(LeaseRentRevision).filter(
            LeaseRentRevision.organization_id == context.organization_id,
            LeaseRentRevision.lease_id == lease.id,
            LeaseRentRevision.effective_date <= period_start,
        ).order_by(LeaseRentRevision.effective_date.desc(), LeaseRentRevision.id.desc()).first()
        applicable_rent = revision.monthly_rent if revision else lease.monthly_rent
        item = RentCharge(
            organization_id=context.organization_id,
            lease_id=lease.id,
            period_start=period_start,
            period_end=period_end,
            due_date=due_date,
            rent_amount=applicable_rent,
            charges_amount=0,
            total_amount=applicable_rent,
            currency=lease.currency,
            status="due",
            receipt_number=f"QUITT-{context.organization_id}-{lease.id}-{period_start:%Y%m}",
        )
        db.add(item)
        db.flush()
        record_audit(db, context, "create", "rent_charge", item.id, details={"generated": True})
        record_domain_event(
            db, context, "rent_charge.generated", "rent_charge", item.id,
            {"lease_id": lease.id, "period_start": period_start.isoformat()},
        )
        created.append(item)
    db.commit()
    return {
        "period_start": period_start,
        "period_end": period_end,
        "created_count": len(created),
        "skipped_count": skipped,
        "charge_ids": [item.id for item in created],
    }


@router.get("/payments/{payment_id}/receipt")
def payment_receipt(
    payment_id: int,
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    payment = db.query(RentPayment).join(
        RentCharge, RentCharge.id == RentPayment.charge_id
    ).join(Lease, Lease.id == RentCharge.lease_id).join(
        Property, Property.id == Lease.property_id
    ).filter(
        RentPayment.id == payment_id,
        RentPayment.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not payment:
        raise HTTPException(404, "Paiement introuvable.")
    charge = db.query(RentCharge).filter(
        RentCharge.id == payment.charge_id,
        RentCharge.organization_id == context.organization_id,
    ).first()
    if not charge:
        raise HTTPException(404, "Appel de loyer introuvable.")
    lease = _lease(db, context, charge.lease_id)
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=A4)
    canvas.setTitle(f"Quittance {charge.receipt_number or payment.id}")
    canvas.setFont("Helvetica-Bold", 16)
    canvas.drawString(72, 780, "QUITTANCE DE LOYER")
    canvas.setFont("Helvetica", 11)
    lines = [
        f"Référence : {charge.receipt_number or f'PAI-{payment.id}'}",
        f"Locataire : {lease.tenant_name}",
        f"Période : {charge.period_start.isoformat()} au {charge.period_end.isoformat()}",
        f"Montant encaissé : {payment.amount:.2f} {charge.currency}",
        f"Date de paiement : {payment.paid_at.date().isoformat()}",
        f"Mode : {payment.method}",
        f"Référence paiement : {payment.reference or '—'}",
    ]
    for offset, line in enumerate(lines):
        canvas.drawString(72, 735 - offset * 22, line)
    canvas.setFont("Helvetica-Oblique", 8)
    canvas.drawString(72, 560, "Document généré par IMMO-PILOT ; sa conformité doit être vérifiée selon la situation du bail.")
    canvas.save()
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="quittance-{payment.id}.pdf"'},
    )


@router.get("/payments", response_model=list[RentPaymentRead])
def list_payments(
    charge_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    query = db.query(RentPayment).join(
        RentCharge, RentCharge.id == RentPayment.charge_id
    ).join(Lease, Lease.id == RentCharge.lease_id).join(
        Property, Property.id == Lease.property_id
    ).filter(
        RentPayment.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    )
    if charge_id:
        query = query.filter(RentPayment.charge_id == charge_id)
    return query.order_by(RentPayment.paid_at.desc(), RentPayment.id.desc()).offset(offset).limit(limit).all()


@router.post("/payments", response_model=RentPaymentRead, status_code=201)
def record_payment(
    payload: RentPaymentCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    charge = db.query(RentCharge).join(Lease, Lease.id == RentCharge.lease_id).join(
        Property, Property.id == Lease.property_id
    ).filter(
        RentCharge.id == payload.charge_id,
        RentCharge.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first()
    if not charge:
        raise HTTPException(404, "Appel de loyer introuvable.")
    if charge.status == "void":
        raise HTTPException(409, "Un appel de loyer annulé ne peut pas être encaissé.")
    current_paid = _paid_amount(db, charge.id)
    if current_paid + payload.amount > charge.total_amount:
        raise HTTPException(409, "Le paiement dépasse le solde restant de l'appel de loyer.")
    item = RentPayment(organization_id=context.organization_id, **payload.model_dump())
    db.add(item)
    db.flush()
    paid = current_paid + payload.amount
    charge.status = "paid" if paid >= charge.total_amount else "partial"
    charge.paid_at = utcnow() if charge.status == "paid" else None
    record_audit(db, context, "create", "rent_payment", item.id, details={"charge_id": charge.id})
    record_domain_event(
        db, context, "rent_payment.recorded", "rent_charge", charge.id,
        {"payment_id": item.id, "amount": item.amount, "charge_status": charge.status},
    )
    db.commit()
    db.refresh(item)
    return item


@router.get("/summary", response_model=dict[str, float])
def ledger_summary(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    charges = db.query(RentCharge).filter(
        RentCharge.organization_id == context.organization_id,
        RentCharge.status != "void",
    ).all()
    paid = sum((min(_paid_amount(db, item.id), item.total_amount) for item in charges), Decimal("0"))
    billed = sum((item.total_amount for item in charges), Decimal("0"))
    outstanding = max(billed - paid, Decimal("0"))
    return {
        "charge_count": float(len(charges)),
        "billed_amount": float(billed),
        "paid_amount": float(paid),
        "outstanding_amount": float(outstanding),
        "overdue_count": float(sum(item.status == "overdue" for item in charges)),
    }


@router.post("/reconcile", response_model=dict[str, object])
def reconcile_charge_statuses(
    as_of: date = Query(default_factory=date.today),
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    charges = db.query(RentCharge).filter(
        RentCharge.organization_id == context.organization_id,
        RentCharge.status != "void",
    ).all()
    changed = 0
    counts = {"paid": 0, "partial": 0, "overdue": 0, "due": 0}
    for charge in charges:
        paid = _paid_amount(db, charge.id)
        if paid >= charge.total_amount:
            next_status = "paid"
            charge.paid_at = charge.paid_at or utcnow()
        elif paid > 0:
            next_status = "overdue" if charge.due_date < as_of else "partial"
            charge.paid_at = None
        else:
            next_status = "overdue" if charge.due_date < as_of else "due"
            charge.paid_at = None
        if charge.status != next_status:
            changed += 1
            charge.status = next_status
        counts[next_status] += 1
    record_audit(db, context, "reconcile", "rent_charges", details={"as_of": as_of.isoformat(), "changed": changed})
    db.commit()
    return {"as_of": as_of, "processed_count": len(charges), "changed_count": changed, "status_counts": counts}


@router.get("/arrears", response_model=list[dict[str, object]])
def list_arrears(
    as_of: date = Query(default_factory=date.today),
    minimum_days: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    charges = db.query(RentCharge, Lease, Property).join(
        Lease, Lease.id == RentCharge.lease_id,
    ).join(Property, Property.id == Lease.property_id).filter(
        RentCharge.organization_id == context.organization_id,
        Lease.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        RentCharge.status != "void",
    ).order_by(RentCharge.due_date.asc()).all()
    result: list[dict[str, object]] = []
    for charge, lease, property_item in charges:
        paid = _paid_amount(db, charge.id)
        outstanding = max(charge.total_amount - paid, Decimal("0")).quantize(Decimal("0.01"))
        days_overdue = max((as_of - charge.due_date).days, 0) if outstanding else 0
        if outstanding <= 0 or days_overdue < minimum_days:
            continue
        result.append({
            "charge_id": charge.id,
            "lease_id": lease.id,
            "property_id": property_item.id,
            "property_name": property_item.name,
            "tenant_name": lease.tenant_name,
            "tenant_email": lease.tenant_email,
            "due_date": charge.due_date,
            "days_overdue": days_overdue,
            "total_amount": float(charge.total_amount),
            "paid_amount": float(paid.quantize(Decimal("0.01"))),
            "outstanding_amount": float(outstanding),
            "status": "overdue" if charge.due_date < as_of else "partial",
            "priority": "high" if days_overdue >= 30 else "normal",
        })
    return result


@router.get("/reminders/preview", response_model=dict[str, object])
def preview_payment_reminders(
    as_of: date = Query(default_factory=date.today),
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    arrears = list_arrears(as_of=as_of, minimum_days=1, context=context, db=db)
    reminders = [{
        "charge_id": item["charge_id"],
        "tenant_name": item["tenant_name"],
        "tenant_email": item["tenant_email"],
        "subject": f"Relance de paiement - {item['property_name']}",
        "message": (
            f"Le montant restant dû est de {item['outstanding_amount']} EUR "
            f"avec {item['days_overdue']} jour(s) de retard."
        ),
        "priority": item["priority"],
        "delivery": "manual",
    } for item in arrears]
    return {
        "as_of": as_of,
        "count": len(reminders),
        "reminders": reminders,
        "disclaimer": "Aucun message n'est envoyé sans connecteur de messagerie configuré.",
    }


@router.get("/owner-statement", response_model=dict[str, object])
def owner_statement(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    if start_date and end_date and end_date < start_date:
        raise HTTPException(422, "La période de l'état propriétaire est invalide.")
    leases = db.query(Lease, Property).join(Property, Property.id == Lease.property_id).filter(
        Lease.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
    ).all()
    rows = []
    for lease, property_item in leases:
        charges_query = db.query(RentCharge).filter(
            RentCharge.organization_id == context.organization_id,
            RentCharge.lease_id == lease.id,
            RentCharge.status != "void",
        )
        if start_date:
            charges_query = charges_query.filter(RentCharge.period_end >= start_date)
        if end_date:
            charges_query = charges_query.filter(RentCharge.period_start <= end_date)
        charges = charges_query.all()
        charge_ids = [item.id for item in charges]
        payments_query = db.query(RentPayment).filter(
            RentPayment.organization_id == context.organization_id,
            RentPayment.charge_id.in_(charge_ids or {-1}),
            RentPayment.status == "confirmed",
        )
        if start_date:
            payments_query = payments_query.filter(RentPayment.paid_at >= datetime.combine(start_date, datetime.min.time()))
        if end_date:
            payments_query = payments_query.filter(RentPayment.paid_at <= datetime.combine(end_date, datetime.max.time()))
        payments = payments_query.all()
        expenses_query = db.query(Expense).filter(
            Expense.organization_id == context.organization_id,
            Expense.property_id == property_item.id,
        )
        if start_date:
            expenses_query = expenses_query.filter(Expense.expense_date >= start_date)
        if end_date:
            expenses_query = expenses_query.filter(Expense.expense_date <= end_date)
        expenses = expenses_query.all()
        billed = float(sum((item.total_amount for item in charges), Decimal("0")))
        collected = float(sum((item.amount for item in payments), Decimal("0")))
        costs = float(sum((item.amount for item in expenses), Decimal("0")))
        rows.append({
            "property_id": property_item.id,
            "property_name": property_item.name,
            "lease_id": lease.id,
            "tenant_name": lease.tenant_name,
            "currency": lease.currency,
            "billed_amount": billed,
            "collected_amount": collected,
            "outstanding_amount": round(max(billed - collected, 0), 2),
            "expenses_amount": costs,
            "net_collected_amount": round(collected - costs, 2),
        })
    return {
        "start_date": start_date,
        "end_date": end_date,
        "rows": rows,
        "totals": {
            "billed_amount": round(sum(item["billed_amount"] for item in rows), 2),
            "collected_amount": round(sum(item["collected_amount"] for item in rows), 2),
            "outstanding_amount": round(sum(item["outstanding_amount"] for item in rows), 2),
            "expenses_amount": round(sum(item["expenses_amount"] for item in rows), 2),
            "net_collected_amount": round(sum(item["net_collected_amount"] for item in rows), 2),
        },
        "disclaimer": "État opérationnel à rapprocher avec les justificatifs et la comptabilité.",
    }


@router.get("/fiscal-summary", response_model=dict[str, object])
def fiscal_summary(
    year: int = Query(..., ge=2000, le=2200),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    leases = db.query(Lease).filter(Lease.organization_id == context.organization_id).all()
    lease_ids = {item.id for item in leases}
    property_ids = {item.property_id for item in leases}
    charges = [
        item for item in db.query(RentCharge).filter(
            RentCharge.organization_id == context.organization_id,
            RentCharge.status != "void",
        ).all()
        if item.lease_id in lease_ids and item.period_start.year == year
    ]
    payments = [
        item for item in db.query(RentPayment).filter(
            RentPayment.organization_id == context.organization_id,
            RentPayment.status == "confirmed",
        ).all()
        if item.paid_at.year == year
    ]
    charge_ids = {item.id for item in charges}
    expenses = [
        item for item in db.query(Expense).filter(
            Expense.organization_id == context.organization_id,
            Expense.property_id.in_(property_ids or {-1}),
        ).all()
        if item.expense_date.year == year
    ]
    by_category: dict[str, float] = {}
    for item in expenses:
        by_category[item.category] = round(by_category.get(item.category, 0) + float(item.amount), 2)
    collected = sum((item.amount for item in payments if item.charge_id in charge_ids), Decimal("0"))
    billed = sum((item.total_amount for item in charges), Decimal("0"))
    expenses_total = sum((item.amount for item in expenses), Decimal("0"))
    return {
        "year": year,
        "charge_count": len(charges),
        "billed_rents": float(sum((item.rent_amount for item in charges), Decimal("0"))),
        "billed_charges": float(sum((item.charges_amount for item in charges), Decimal("0"))),
        "billed_total": float(billed),
        "collected_total": float(collected),
        "outstanding_total": float(max(billed - collected, Decimal("0"))),
        "deductible_expenses": float(expenses_total),
        "taxable_estimate": float(collected - expenses_total),
        "expenses_by_category": by_category,
        "disclaimer": "Synthèse indicative à contrôler avec votre régime fiscal et votre expert-comptable.",
    }
