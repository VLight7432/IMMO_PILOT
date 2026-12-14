from fastapi import APIRouter, Depends, HTTPException
from decimal import Decimal
from sqlalchemy.orm import Session

from ..database import get_db, ensure_service_requests_table
from ..models import Document, Lease, Property, RentCharge, RentPayment, ServiceRequest
from ..schemas import ServiceRequestCreate, ServiceRequestRead, ServiceRequestUpdate
from ..tenancy import TenantContext, get_tenant_context, require_roles, site_scope

router = APIRouter(prefix="/api/v1/portals", tags=["portals"])


def _overview(leases: list[Lease], db: Session, organization_id: int, role: str) -> dict[str, object]:
    lease_ids = {item.id for item in leases}
    properties = db.query(Property).filter(
        Property.organization_id == organization_id,
        Property.id.in_({item.property_id for item in leases} or {-1}),
    ).all()
    charges = db.query(RentCharge).filter(
        RentCharge.organization_id == organization_id,
        RentCharge.lease_id.in_(lease_ids or {-1}),
        RentCharge.status != "void",
    ).order_by(RentCharge.period_start.desc()).all()
    payments = db.query(RentPayment).filter(
        RentPayment.organization_id == organization_id,
        RentPayment.charge_id.in_({item.id for item in charges} or {-1}),
        RentPayment.status == "confirmed",
    ).order_by(RentPayment.paid_at.desc()).all()
    documents = db.query(Document).filter(
        Document.organization_id == organization_id,
        Document.property_id.in_({item.property_id for item in leases} or {-1}),
        Document.deleted_at.is_(None),
    ).order_by(Document.created_at.desc()).all()
    paid_by_charge: dict[int, Decimal] = {}
    for payment in payments:
        paid_by_charge[payment.charge_id] = paid_by_charge.get(payment.charge_id, Decimal("0")) + payment.amount
    return {
        "role": role,
        "capabilities": {
            "view_financials": role == "owner",
            "download_documents": True,
            "submit_requests": False,
        },
        "properties": [
            {"id": item.id, "name": item.name, "address": item.address, "city": item.city}
            for item in properties
        ],
        "leases": [
            {
                "id": item.id,
                "property_id": item.property_id,
                "tenant_name": item.tenant_name,
                "monthly_rent": float(item.monthly_rent),
                "currency": item.currency,
                "start_date": item.start_date,
                "end_date": item.end_date,
                "status": item.status,
            }
            for item in leases
        ],
        "charges": [
            {
                "id": item.id,
                "lease_id": item.lease_id,
                "period_start": item.period_start,
                "period_end": item.period_end,
                "due_date": item.due_date,
                "total_amount": float(item.total_amount),
                "paid_amount": float(paid_by_charge.get(item.id, Decimal("0")).quantize(Decimal("0.01"))),
                "status": item.status,
                "receipt_number": item.receipt_number,
            }
            for item in charges
        ],
        "payments": [
            {
                "id": item.id,
                "charge_id": item.charge_id,
                "amount": float(item.amount),
                "paid_at": item.paid_at,
                "method": item.method,
                "reference": item.reference,
            }
            for item in payments
        ],
        "documents": [
            {
                "id": item.id,
                "property_id": item.property_id,
                "filename": item.filename,
                "content_type": item.content_type,
                "size_bytes": item.size_bytes,
                "created_at": item.created_at,
                "retention_until": item.retention_until,
            }
            for item in documents
        ],
        "summary": {
            "lease_count": len(leases),
            "billed_total": float(sum((item.total_amount for item in charges), Decimal("0"))),
            "paid_total": float(sum((item.amount for item in payments), Decimal("0"))),
            "outstanding_total": float(max(
                sum((item.total_amount for item in charges), Decimal("0"))
                - sum((item.amount for item in payments), Decimal("0")),
                Decimal("0"),
            )),
        },
    }


@router.get("/owner/overview", response_model=dict[str, object])
def owner_overview(
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    leases = db.query(Lease).join(Property, Property.id == Lease.property_id).filter(
        Lease.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).all()
    return _overview(leases, db, context.organization_id, "owner")


@router.get("/tenant/overview", response_model=dict[str, object])
def tenant_overview(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    leases = db.query(Lease).filter(
        Lease.organization_id == context.organization_id,
        Lease.tenant_email.ilike(context.user.email),
        Lease.status == "active",
        site_scope(context, Property.site_id),
    ).all()
    if not leases:
        raise HTTPException(404, "Aucun bail actif associé à ce compte.")
    return _overview(leases, db, context.organization_id, "tenant")


def _tenant_lease(db: Session, context: TenantContext, property_id: int, lease_id: int | None = None) -> Lease:
    query = db.query(Lease).join(Property, Property.id == Lease.property_id).filter(
        Lease.organization_id == context.organization_id,
        Lease.property_id == property_id,
        Property.organization_id == context.organization_id,
        Lease.tenant_email.ilike(context.user.email),
        Lease.status == "active",
    )
    if lease_id is not None:
        query = query.filter(Lease.id == lease_id)
    lease = query.first()
    if not lease:
        raise HTTPException(404, "Aucun bail actif associé à ce bien pour ce compte.")
    return lease


@router.post("/tenant/requests", response_model=ServiceRequestRead, status_code=201)
def create_tenant_request(
    payload: ServiceRequestCreate,
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    ensure_service_requests_table(db.get_bind())
    lease = _tenant_lease(db, context, payload.property_id, payload.lease_id)
    item = ServiceRequest(
        **payload.model_dump(exclude={"lease_id"}),
        organization_id=context.organization_id,
        lease_id=lease.id,
        requester_user_id=context.user.id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/tenant/requests", response_model=list[ServiceRequestRead])
def list_tenant_requests(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    ensure_service_requests_table(db.get_bind())
    return db.query(ServiceRequest).join(
        Lease, Lease.id == ServiceRequest.lease_id
    ).join(
        Property, Property.id == ServiceRequest.property_id
    ).filter(
        ServiceRequest.organization_id == context.organization_id,
        Lease.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        Lease.status == "active",
        site_scope(context, Property.site_id),
        Lease.tenant_email.ilike(context.user.email),
    ).order_by(ServiceRequest.created_at.desc()).all()


@router.get("/staff/requests", response_model=list[ServiceRequestRead])
def list_staff_requests(
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    ensure_service_requests_table(db.get_bind())
    return db.query(ServiceRequest).join(
        Property, Property.id == ServiceRequest.property_id
    ).filter(
        ServiceRequest.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
    ).order_by(ServiceRequest.created_at.desc()).all()


@router.patch("/staff/requests/{request_id}", response_model=ServiceRequestRead)
def update_staff_request(
    request_id: int,
    payload: ServiceRequestUpdate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    ensure_service_requests_table(db.get_bind())
    item = db.query(ServiceRequest).join(
        Property, Property.id == ServiceRequest.property_id
    ).filter(
        ServiceRequest.id == request_id,
        ServiceRequest.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
    ).first()
    if not item:
        raise HTTPException(404, "Demande de service introuvable.")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return item
