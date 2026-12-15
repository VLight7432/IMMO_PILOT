from datetime import date, datetime, timedelta
from statistics import median
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..audit import record_audit
from ..entitlements import enforce_agency_task_limit
from ..domain_events import record_domain_event
from ..database import get_db
from ..models import AgencyAppointment, AgencyComparable, AgencyComplianceCheck, AgencyContact, AgencyEstimate, AgencyLeadEnrollment, AgencyLeadSequence, AgencyListing, AgencyListingPublication, AgencyMandate, AgencyOpportunity, AgencySignatureEnvelope, AgencySignatureRecipient, AgencyTask, Document, Organization, Property
from ..time_utils import utc_naive, utcnow
from ..schemas import (
    AgencyContactCreate,
    AgencyContactRead,
    AgencyComplianceCheckCreate,
    AgencyComplianceCheckRead,
    AgencyComparableCreate,
    AgencyComparableRead,
    AgencyEstimateCreate,
    AgencyEstimateRead,
    AgencyAppointmentCreate,
    AgencyAppointmentRead,
    AgencySignatureEnvelopeCreate,
    AgencySignatureEnvelopeRead,
    AgencySignatureRecipientRead,
    AgencyListingCreate,
    AgencyListingPublicationCreate,
    AgencyListingPublicationRead,
    AgencyListingRead,
    AgencyLeadEnrollmentCreate,
    AgencyLeadEnrollmentRead,
    AgencyLeadSequenceCreate,
    AgencyLeadSequenceRead,
    AgencyMandateCreate,
    AgencyMandateRead,
    AgencyOpportunityCreate,
    AgencyOpportunityRead,
    AgencyTaskCreate,
    AgencyTaskRead,
)
from ..tenancy import TenantContext, get_tenant_context, require_roles, site_scope

router = APIRouter(prefix="/api/v1/agency", tags=["agency"])


def _agency_context(context: TenantContext, db: Session) -> None:
    organization = db.query(Organization).filter_by(id=context.organization_id).first()
    if not organization or organization.brand != "AGENCY":
        raise HTTPException(403, "Cette fonctionnalité est réservée aux organisations AGENCY.")


def _contact(db: Session, context: TenantContext, contact_id: int | None) -> AgencyContact | None:
    if contact_id is None:
        return None
    item = db.query(AgencyContact).filter_by(id=contact_id, organization_id=context.organization_id).first()
    if not item:
        raise HTTPException(404, "Contact agence introuvable.")
    return item


def _property(db: Session, context: TenantContext, property_id: int) -> Property:
    item = db.query(Property).filter(
        Property.id == property_id,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Bien immobilier introuvable.")
    return item


@router.get("/contacts", response_model=list[AgencyContactRead])
def list_contacts(
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    query = db.query(AgencyContact).filter(AgencyContact.organization_id == context.organization_id)
    if status:
        query = query.filter(AgencyContact.status == status)
    return query.order_by(AgencyContact.created_at.desc()).offset(offset).limit(limit).all()


@router.get("/dashboard", response_model=dict[str, object])
def agency_dashboard(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    contacts = db.query(AgencyContact).filter(
        AgencyContact.organization_id == context.organization_id,
    ).all()
    opportunities = db.query(AgencyOpportunity).filter(
        AgencyOpportunity.organization_id == context.organization_id,
    ).all()
    mandates = db.query(AgencyMandate).filter(
        AgencyMandate.organization_id == context.organization_id,
    ).all()
    open_opportunities = [item for item in opportunities if item.stage not in {"won", "lost", "closed"}]
    pipeline_amount = sum(item.amount or 0 for item in open_opportunities)
    weighted_pipeline = sum((item.amount or 0) * (item.probability or 0) / 100 for item in open_opportunities)
    stage_counts: dict[str, int] = {}
    for item in opportunities:
        stage_counts[item.stage] = stage_counts.get(item.stage, 0) + 1
    won_count = stage_counts.get("won", 0)
    closed_count = won_count + stage_counts.get("lost", 0)
    return {
        "contact_count": len(contacts),
        "active_contact_count": sum(item.status == "active" for item in contacts),
        "opportunity_count": len(opportunities),
        "open_opportunity_count": len(open_opportunities),
        "pipeline_amount": pipeline_amount,
        "weighted_pipeline": weighted_pipeline,
        "active_mandate_count": sum(item.status == "active" for item in mandates),
        "draft_mandate_count": sum(item.status == "draft" for item in mandates),
        "stage_counts": stage_counts,
        "won_count": won_count,
        "conversion_rate": round(won_count / closed_count * 100, 1) if closed_count else None,
    }


@router.get("/action-plan", response_model=dict[str, object])
def agency_action_plan(
    as_of: date = Query(default_factory=date.today),
    horizon_days: int = Query(default=7, ge=1, le=90),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    horizon = as_of + timedelta(days=horizon_days)
    actions: list[dict[str, object]] = []
    tasks = db.query(AgencyTask).filter(
        AgencyTask.organization_id == context.organization_id,
        AgencyTask.status.in_(["open", "in_progress"]),
        AgencyTask.due_date.is_not(None),
        AgencyTask.due_date <= horizon,
    ).order_by(AgencyTask.due_date.asc()).all()
    for task in tasks:
        overdue = task.due_date < as_of
        actions.append({
            "kind": "task",
            "resource_id": task.id,
            "title": task.title,
            "due_date": task.due_date,
            "priority": "high" if overdue or task.priority == "high" else task.priority,
            "status": "overdue" if overdue else "upcoming",
            "detail": task.notes,
        })
    checks = db.query(AgencyComplianceCheck).filter(
        AgencyComplianceCheck.organization_id == context.organization_id,
        AgencyComplianceCheck.status.in_(["pending", "in_review"]),
        AgencyComplianceCheck.due_date.is_not(None),
        AgencyComplianceCheck.due_date <= horizon,
    ).order_by(AgencyComplianceCheck.due_date.asc()).all()
    for check in checks:
        overdue = check.due_date < as_of
        actions.append({
            "kind": "compliance",
            "resource_id": check.id,
            "title": f"Contrôle {check.check_type}",
            "due_date": check.due_date,
            "priority": "high" if overdue else "normal",
            "status": "overdue" if overdue else "upcoming",
            "detail": check.notes,
        })
    appointments = db.query(AgencyAppointment).filter(
        AgencyAppointment.organization_id == context.organization_id,
        AgencyAppointment.status == "scheduled",
        AgencyAppointment.starts_at >= datetime.combine(as_of, datetime.min.time()),
        AgencyAppointment.starts_at <= datetime.combine(horizon, datetime.max.time()),
    ).order_by(AgencyAppointment.starts_at.asc()).all()
    for appointment in appointments:
        actions.append({
            "kind": "appointment",
            "resource_id": appointment.id,
            "title": appointment.title,
            "due_date": appointment.starts_at.date(),
            "priority": "normal",
            "status": "upcoming",
            "detail": appointment.location,
        })
    actions.sort(key=lambda item: (item["status"] != "overdue", item["due_date"], item["priority"] != "high"))
    return {
        "as_of": as_of,
        "horizon_days": horizon_days,
        "count": len(actions),
        "overdue_count": sum(item["status"] == "overdue" for item in actions),
        "actions": actions,
    }


@router.post("/contacts", response_model=AgencyContactRead, status_code=201)
def create_contact(
    payload: AgencyContactCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire", "collaborateur")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    item = AgencyContact(organization_id=context.organization_id, **payload.model_dump())
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_contact", item.id)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/contacts/{contact_id}", response_model=AgencyContactRead)
def update_contact(
    contact_id: int,
    payload: AgencyContactCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire", "collaborateur")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    item = _contact(db, context, contact_id)
    assert item is not None
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    record_audit(db, context, "update", "agency_contact", item.id)
    db.commit()
    db.refresh(item)
    return item


@router.get("/opportunities", response_model=list[AgencyOpportunityRead])
def list_opportunities(
    stage: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    query = db.query(AgencyOpportunity).filter(AgencyOpportunity.organization_id == context.organization_id)
    if stage:
        query = query.filter(AgencyOpportunity.stage == stage)
    return query.order_by(AgencyOpportunity.updated_at.desc()).offset(offset).limit(limit).all()


@router.post("/opportunities", response_model=AgencyOpportunityRead, status_code=201)
def create_opportunity(
    payload: AgencyOpportunityCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire", "collaborateur")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    _contact(db, context, payload.contact_id)
    if payload.property_id is not None:
        _property(db, context, payload.property_id)
    item = AgencyOpportunity(organization_id=context.organization_id, **payload.model_dump())
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_opportunity", item.id)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/opportunities/{opportunity_id}", response_model=AgencyOpportunityRead)
def update_opportunity(
    opportunity_id: int,
    payload: AgencyOpportunityCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire", "collaborateur")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    item = db.query(AgencyOpportunity).filter_by(id=opportunity_id, organization_id=context.organization_id).first()
    if not item:
        raise HTTPException(404, "Opportunité agence introuvable.")
    _contact(db, context, payload.contact_id)
    if payload.property_id is not None:
        _property(db, context, payload.property_id)
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    record_audit(db, context, "update", "agency_opportunity", item.id)
    db.commit()
    db.refresh(item)
    return item


@router.get("/mandates", response_model=list[AgencyMandateRead])
def list_mandates(
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    query = db.query(AgencyMandate).filter(AgencyMandate.organization_id == context.organization_id)
    if status:
        query = query.filter(AgencyMandate.status == status)
    return query.order_by(AgencyMandate.created_at.desc()).offset(offset).limit(limit).all()


@router.post("/mandates", response_model=AgencyMandateRead, status_code=201)
def create_mandate(
    payload: AgencyMandateCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    _property(db, context, payload.property_id)
    _contact(db, context, payload.contact_id)
    item = AgencyMandate(organization_id=context.organization_id, **payload.model_dump())
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_mandate", item.id)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/mandates/{mandate_id}", response_model=AgencyMandateRead)
def update_mandate(
    mandate_id: int,
    payload: AgencyMandateCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    item = db.query(AgencyMandate).filter_by(id=mandate_id, organization_id=context.organization_id).first()
    if not item:
        raise HTTPException(404, "Mandat agence introuvable.")
    _property(db, context, payload.property_id)
    _contact(db, context, payload.contact_id)
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    record_audit(db, context, "update", "agency_mandate", item.id)
    db.commit()
    db.refresh(item)
    return item


@router.get("/compliance-checks", response_model=list[AgencyComplianceCheckRead])
def list_compliance_checks(
    status: str | None = Query(default=None, pattern=r"^(pending|completed|waived)$"),
    mandate_id: int | None = Query(default=None, ge=1),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    query = db.query(AgencyComplianceCheck).filter(
        AgencyComplianceCheck.organization_id == context.organization_id,
    )
    if status:
        query = query.filter(AgencyComplianceCheck.status == status)
    if mandate_id:
        query = query.filter(AgencyComplianceCheck.mandate_id == mandate_id)
    return query.order_by(AgencyComplianceCheck.due_date.is_(None), AgencyComplianceCheck.due_date).all()


@router.post("/compliance-checks", response_model=AgencyComplianceCheckRead, status_code=201)
def create_compliance_check(
    payload: AgencyComplianceCheckCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    mandate = db.query(AgencyMandate).filter_by(
        id=payload.mandate_id, organization_id=context.organization_id,
    ).first()
    if not mandate:
        raise HTTPException(404, "Mandat agence introuvable.")
    completed = payload.status in {"completed", "waived"}
    item = AgencyComplianceCheck(
        organization_id=context.organization_id,
        completed_at=utcnow() if completed else None,
        completed_by=context.user.id if completed else None,
        **payload.model_dump(),
    )
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_compliance_check", item.id)
    record_domain_event(
        db, context, "agency_compliance_check.created", "agency_compliance_check", item.id,
        {"mandate_id": item.mandate_id, "check_type": item.check_type, "status": item.status},
    )
    db.commit()
    db.refresh(item)
    return item


@router.patch("/compliance-checks/{check_id}", response_model=AgencyComplianceCheckRead)
def update_compliance_check(
    check_id: int,
    payload: AgencyComplianceCheckCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    item = db.query(AgencyComplianceCheck).filter_by(
        id=check_id, organization_id=context.organization_id,
    ).first()
    if not item:
        raise HTTPException(404, "Contrôle de conformité introuvable.")
    mandate = db.query(AgencyMandate).filter_by(
        id=payload.mandate_id, organization_id=context.organization_id,
    ).first()
    if not mandate:
        raise HTTPException(404, "Mandat agence introuvable.")
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    completed = item.status in {"completed", "waived"}
    item.completed_at = utcnow() if completed else None
    item.completed_by = context.user.id if completed else None
    record_audit(db, context, "update", "agency_compliance_check", item.id)
    record_domain_event(
        db, context, "agency_compliance_check.updated", "agency_compliance_check", item.id,
        {"mandate_id": item.mandate_id, "check_type": item.check_type, "status": item.status},
    )
    db.commit()
    db.refresh(item)
    return item


@router.get("/comparables", response_model=list[AgencyComparableRead])
def list_comparables(
    property_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    query = db.query(AgencyComparable).filter(AgencyComparable.organization_id == context.organization_id)
    if property_id:
        query = query.filter(AgencyComparable.property_id == property_id)
    return query.order_by(AgencyComparable.transaction_date.desc(), AgencyComparable.created_at.desc()).offset(offset).limit(limit).all()


@router.post("/comparables", response_model=AgencyComparableRead, status_code=201)
def create_comparable(
    payload: AgencyComparableCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    _property(db, context, payload.property_id)
    item = AgencyComparable(organization_id=context.organization_id, **payload.model_dump())
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_comparable", item.id)
    record_domain_event(
        db, context, "agency_comparable.created", "agency_comparable", item.id,
        {"property_id": item.property_id, "sale_price": item.sale_price, "surface_m2": item.surface_m2},
    )
    db.commit()
    db.refresh(item)
    return item


@router.get("/estimates", response_model=list[AgencyEstimateRead])
def list_estimates(
    property_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    query = db.query(AgencyEstimate).filter(AgencyEstimate.organization_id == context.organization_id)
    if property_id:
        query = query.filter(AgencyEstimate.property_id == property_id)
    return query.order_by(AgencyEstimate.created_at.desc()).offset(offset).limit(limit).all()


@router.post("/estimates", response_model=AgencyEstimateRead, status_code=201)
def create_estimate(
    payload: AgencyEstimateCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    property_item = _property(db, context, payload.property_id)
    comparables = db.query(AgencyComparable).filter(
        AgencyComparable.organization_id == context.organization_id,
        AgencyComparable.property_id == payload.property_id,
    ).all()
    if not comparables:
        raise HTTPException(422, "Ajoutez au moins un comparable avant de calculer une estimation.")
    prices_m2 = [float(item.sale_price) / item.surface_m2 for item in comparables]
    median_price_m2 = median(prices_m2)
    adjusted_price_m2 = median_price_m2 * (1 + payload.adjustment_percent / 100)
    central_value = adjusted_price_m2 * property_item.surface_m2
    spread = 0.05 if len(comparables) >= 5 else 0.10
    confidence = "high" if len(comparables) >= 5 else "medium" if len(comparables) >= 3 else "low"
    item = AgencyEstimate(
        organization_id=context.organization_id,
        property_id=payload.property_id,
        low_value=round(central_value * (1 - spread), 2),
        central_value=round(central_value, 2),
        high_value=round(central_value * (1 + spread), 2),
        price_m2=round(adjusted_price_m2, 2),
        comparable_count=len(comparables),
        confidence=confidence,
        assumptions=json.dumps({
            "adjustment_percent": payload.adjustment_percent,
            "spread_percent": spread * 100,
            "surface_m2": property_item.surface_m2,
            "comparable_ids": [item.id for item in comparables],
            "notes": payload.notes,
        }, ensure_ascii=False, sort_keys=True),
        created_by=context.user.id,
    )
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_estimate", item.id)
    record_domain_event(
        db, context, "agency_estimate.created", "agency_estimate", item.id,
        {"property_id": item.property_id, "central_value": item.central_value, "confidence": item.confidence},
    )
    db.commit()
    db.refresh(item)
    return item


@router.get("/appointments", response_model=list[AgencyAppointmentRead])
def list_appointments(
    status: str | None = Query(default=None, pattern=r"^(scheduled|confirmed|completed|cancelled|no_show)$"),
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    query = db.query(AgencyAppointment).filter(AgencyAppointment.organization_id == context.organization_id)
    if status:
        query = query.filter(AgencyAppointment.status == status)
    if from_date:
        query = query.filter(AgencyAppointment.starts_at >= from_date)
    if to_date:
        query = query.filter(AgencyAppointment.starts_at <= to_date)
    return query.order_by(AgencyAppointment.starts_at).offset(offset).limit(limit).all()


def _validate_appointment_links(db: Session, context: TenantContext, payload: AgencyAppointmentCreate) -> None:
    if payload.ends_at <= payload.starts_at:
        raise HTTPException(422, "La fin du rendez-vous doit être postérieure au début.")
    if payload.property_id is not None:
        _property(db, context, payload.property_id)
    _contact(db, context, payload.contact_id)
    if payload.opportunity_id is not None and not db.query(AgencyOpportunity).filter_by(
        id=payload.opportunity_id, organization_id=context.organization_id,
    ).first():
        raise HTTPException(404, "Opportunité agence introuvable.")
    if payload.mandate_id is not None and not db.query(AgencyMandate).filter_by(
        id=payload.mandate_id, organization_id=context.organization_id,
    ).first():
        raise HTTPException(404, "Mandat agence introuvable.")


@router.post("/appointments", response_model=AgencyAppointmentRead, status_code=201)
def create_appointment(
    payload: AgencyAppointmentCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire", "collaborateur")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    _validate_appointment_links(db, context, payload)
    item = AgencyAppointment(
        organization_id=context.organization_id,
        created_by=context.user.id,
        **payload.model_dump(),
    )
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_appointment", item.id)
    record_domain_event(
        db, context, "agency_appointment.created", "agency_appointment", item.id,
        {"appointment_type": item.appointment_type, "starts_at": item.starts_at.isoformat()},
    )
    db.commit()
    db.refresh(item)
    return item


@router.patch("/appointments/{appointment_id}", response_model=AgencyAppointmentRead)
def update_appointment(
    appointment_id: int,
    payload: AgencyAppointmentCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire", "collaborateur")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    item = db.query(AgencyAppointment).filter_by(
        id=appointment_id, organization_id=context.organization_id,
    ).first()
    if not item:
        raise HTTPException(404, "Rendez-vous agence introuvable.")
    _validate_appointment_links(db, context, payload)
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    record_audit(db, context, "update", "agency_appointment", item.id)
    record_domain_event(
        db, context, "agency_appointment.updated", "agency_appointment", item.id,
        {"status": item.status, "starts_at": item.starts_at.isoformat()},
    )
    db.commit()
    db.refresh(item)
    return item


def _validate_signature_links(db: Session, context: TenantContext, payload: AgencySignatureEnvelopeCreate) -> None:
    if payload.expires_at and utc_naive(payload.expires_at) <= utcnow():
        raise HTTPException(422, "La date d'expiration doit être future.")
    if payload.mandate_id is not None and not db.query(AgencyMandate).filter_by(
        id=payload.mandate_id, organization_id=context.organization_id,
    ).first():
        raise HTTPException(404, "Mandat agence introuvable.")
    if payload.opportunity_id is not None and not db.query(AgencyOpportunity).filter_by(
        id=payload.opportunity_id, organization_id=context.organization_id,
    ).first():
        raise HTTPException(404, "Opportunité agence introuvable.")
    if payload.document_id is not None and not db.query(Document).filter_by(
        id=payload.document_id, organization_id=context.organization_id,
    ).first():
        raise HTTPException(404, "Document agence introuvable.")


@router.get("/signatures", response_model=list[AgencySignatureEnvelopeRead])
def list_signature_envelopes(
    status: str | None = Query(default=None, pattern=r"^(draft|sent|partially_signed|signed|declined|expired)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    query = db.query(AgencySignatureEnvelope).filter(
        AgencySignatureEnvelope.organization_id == context.organization_id,
    )
    if status:
        query = query.filter(AgencySignatureEnvelope.status == status)
    return query.order_by(AgencySignatureEnvelope.created_at.desc()).offset(offset).limit(limit).all()


@router.post("/signatures", response_model=AgencySignatureEnvelopeRead, status_code=201)
def create_signature_envelope(
    payload: AgencySignatureEnvelopeCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    _validate_signature_links(db, context, payload)
    item = AgencySignatureEnvelope(
        organization_id=context.organization_id,
        created_by=context.user.id,
        title=payload.title,
        mandate_id=payload.mandate_id,
        opportunity_id=payload.opportunity_id,
        document_id=payload.document_id,
        provider=payload.provider,
        expires_at=payload.expires_at,
    )
    item.recipients = [
        AgencySignatureRecipient(
            full_name=recipient.full_name,
            email=recipient.email,
            role=recipient.role,
            signing_order=recipient.signing_order,
        )
        for recipient in payload.recipients
    ]
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_signature_envelope", item.id)
    record_domain_event(
        db, context, "agency_signature.created", "agency_signature_envelope", item.id,
        {"provider": item.provider, "recipient_count": len(item.recipients)},
    )
    db.commit()
    db.refresh(item)
    return item


@router.post("/signatures/{envelope_id}/send", response_model=AgencySignatureEnvelopeRead)
def send_signature_envelope(
    envelope_id: int,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    item = db.query(AgencySignatureEnvelope).filter_by(
        id=envelope_id, organization_id=context.organization_id,
    ).first()
    if not item:
        raise HTTPException(404, "Enveloppe de signature introuvable.")
    if item.status != "draft":
        raise HTTPException(409, "Seule une enveloppe brouillon peut être envoyée.")
    item.status = "sent"
    item.sent_at = utcnow()
    item.provider_envelope_id = item.provider_envelope_id or f"{item.provider}-{item.id}"
    record_audit(db, context, "send", "agency_signature_envelope", item.id)
    record_domain_event(
        db, context, "agency_signature.sent", "agency_signature_envelope", item.id,
        {"provider": item.provider, "provider_envelope_id": item.provider_envelope_id},
    )
    db.commit()
    db.refresh(item)
    return item


@router.patch("/signatures/{envelope_id}/recipients/{recipient_id}", response_model=AgencySignatureRecipientRead)
def update_signature_recipient(
    envelope_id: int,
    recipient_id: int,
    status: str = Query(pattern=r"^(pending|signed|declined)$"),
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    item = db.query(AgencySignatureRecipient).join(AgencySignatureEnvelope).filter(
        AgencySignatureRecipient.id == recipient_id,
        AgencySignatureRecipient.envelope_id == envelope_id,
        AgencySignatureEnvelope.organization_id == context.organization_id,
    ).first()
    if not item:
        raise HTTPException(404, "Signataire introuvable.")
    envelope = db.get(AgencySignatureEnvelope, envelope_id)
    item.status = status
    item.signed_at = utcnow() if status == "signed" else None
    if status == "declined":
        envelope.status = "declined"
    elif status == "signed" and all(recipient.status == "signed" for recipient in envelope.recipients):
        envelope.status = "signed"
        envelope.completed_at = utcnow()
    else:
        envelope.status = "partially_signed"
    record_audit(db, context, "update", "agency_signature_recipient", item.id, details={"status": status})
    record_domain_event(
        db, context, "agency_signature.recipient_updated", "agency_signature_envelope", envelope.id,
        {"recipient_id": item.id, "status": status, "envelope_status": envelope.status},
    )
    db.commit()
    db.refresh(item)
    return item


@router.get("/listings", response_model=list[AgencyListingRead])
def list_listings(
    status: str | None = Query(default=None, pattern=r"^(draft|published|paused|withdrawn)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    query = db.query(AgencyListing).filter(AgencyListing.organization_id == context.organization_id)
    if status:
        query = query.filter(AgencyListing.status == status)
    return query.order_by(AgencyListing.updated_at.desc()).offset(offset).limit(limit).all()


@router.post("/listings", response_model=AgencyListingRead, status_code=201)
def create_listing(
    payload: AgencyListingCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    _property(db, context, payload.property_id)
    if payload.mandate_id is not None and not db.query(AgencyMandate).filter_by(
        id=payload.mandate_id, organization_id=context.organization_id,
    ).first():
        raise HTTPException(404, "Mandat agence introuvable.")
    item = AgencyListing(organization_id=context.organization_id, created_by=context.user.id, **payload.model_dump())
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_listing", item.id)
    record_domain_event(db, context, "agency_listing.created", "agency_listing", item.id, {"title": item.title})
    db.commit()
    db.refresh(item)
    return item


@router.post("/listings/{listing_id}/publications", response_model=AgencyListingPublicationRead, status_code=201)
def create_listing_publication(
    listing_id: int,
    payload: AgencyListingPublicationCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    listing = db.query(AgencyListing).filter_by(
        id=listing_id, organization_id=context.organization_id,
    ).first()
    if not listing:
        raise HTTPException(404, "Annonce agence introuvable.")
    if db.query(AgencyListingPublication).filter_by(listing_id=listing_id, portal=payload.portal).first():
        raise HTTPException(409, "Cette annonce est déjà configurée sur ce portail.")
    item = AgencyListingPublication(listing_id=listing_id, portal=payload.portal)
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_listing_publication", item.id, details={"portal": item.portal})
    db.commit()
    db.refresh(item)
    return item


@router.post("/listings/{listing_id}/publications/{publication_id}/publish", response_model=AgencyListingPublicationRead)
def publish_listing(
    listing_id: int,
    publication_id: int,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    item = db.query(AgencyListingPublication).join(AgencyListing).filter(
        AgencyListingPublication.id == publication_id,
        AgencyListingPublication.listing_id == listing_id,
        AgencyListing.organization_id == context.organization_id,
    ).first()
    if not item:
        raise HTTPException(404, "Publication d'annonce introuvable.")
    item.attempts += 1
    item.status = "published"
    item.external_id = item.external_id or f"{item.portal}-{item.listing_id}"
    item.published_at = utcnow()
    item.last_error = ""
    item.listing.status = "published"
    record_audit(db, context, "publish", "agency_listing_publication", item.id, details={"portal": item.portal})
    record_domain_event(
        db, context, "agency_listing.published", "agency_listing", listing_id,
        {"portal": item.portal, "publication_id": item.id, "attempts": item.attempts},
    )
    db.commit()
    db.refresh(item)
    return item


@router.get("/lead-sequences", response_model=list[AgencyLeadSequenceRead])
def list_lead_sequences(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    return db.query(AgencyLeadSequence).filter(
        AgencyLeadSequence.organization_id == context.organization_id,
    ).order_by(AgencyLeadSequence.created_at.desc()).all()


@router.post("/lead-sequences", response_model=AgencyLeadSequenceRead, status_code=201)
def create_lead_sequence(
    payload: AgencyLeadSequenceCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    for step in payload.steps:
        if not isinstance(step.get("title"), str) or not step["title"].strip():
            raise HTTPException(422, "Chaque étape doit contenir un titre.")
        if "delay_days" in step and (not isinstance(step["delay_days"], int) or step["delay_days"] < 0):
            raise HTTPException(422, "delay_days doit être un entier positif.")
    item = AgencyLeadSequence(
        organization_id=context.organization_id,
        created_by=context.user.id,
        steps=json.dumps(payload.steps, ensure_ascii=False),
        **payload.model_dump(exclude={"steps"}),
    )
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_lead_sequence", item.id)
    db.commit()
    db.refresh(item)
    return item


@router.get("/lead-enrollments", response_model=list[AgencyLeadEnrollmentRead])
def list_lead_enrollments(
    status: str | None = Query(default=None, pattern=r"^(active|paused|completed|stopped)$"),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    query = db.query(AgencyLeadEnrollment).filter(
        AgencyLeadEnrollment.organization_id == context.organization_id,
    )
    if status:
        query = query.filter(AgencyLeadEnrollment.status == status)
    return query.order_by(AgencyLeadEnrollment.next_action_at.is_(None), AgencyLeadEnrollment.next_action_at).all()


@router.post("/lead-enrollments", response_model=AgencyLeadEnrollmentRead, status_code=201)
def enroll_lead(
    payload: AgencyLeadEnrollmentCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    _contact(db, context, payload.contact_id)
    sequence = db.query(AgencyLeadSequence).filter_by(
        id=payload.sequence_id, organization_id=context.organization_id, is_active=True,
    ).first()
    if not sequence:
        raise HTTPException(404, "Séquence commerciale active introuvable.")
    if payload.opportunity_id is not None and not db.query(AgencyOpportunity).filter_by(
        id=payload.opportunity_id, organization_id=context.organization_id,
    ).first():
        raise HTTPException(404, "Opportunité agence introuvable.")
    item = AgencyLeadEnrollment(
        organization_id=context.organization_id,
        sequence_id=payload.sequence_id,
        contact_id=payload.contact_id,
        opportunity_id=payload.opportunity_id,
        next_action_at=utcnow(),
    )
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_lead_enrollment", item.id)
    db.commit()
    db.refresh(item)
    return item


@router.post("/lead-enrollments/{enrollment_id}/advance", response_model=AgencyLeadEnrollmentRead)
def advance_lead_enrollment(
    enrollment_id: int,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    item = db.query(AgencyLeadEnrollment).filter_by(
        id=enrollment_id, organization_id=context.organization_id,
    ).first()
    if not item:
        raise HTTPException(404, "Inscription commerciale introuvable.")
    if item.status != "active":
        raise HTTPException(409, "Cette inscription commerciale n'est pas active.")
    sequence = db.get(AgencyLeadSequence, item.sequence_id)
    if not sequence:
        raise HTTPException(404, "Séquence commerciale introuvable.")
    steps = json.loads(sequence.steps or "[]")
    if item.current_step >= len(steps):
        item.status = "completed"
        item.next_action_at = None
    else:
        step = steps[item.current_step]
        enforce_agency_task_limit(db, context.organization_id)
        db.add(AgencyTask(
            organization_id=context.organization_id,
            contact_id=item.contact_id,
            opportunity_id=item.opportunity_id,
            title=step["title"],
            task_type=str(step.get("task_type", "follow_up")),
            priority=str(step.get("priority", "normal")),
            due_date=(utcnow() + timedelta(days=int(step.get("delay_days", 0)))).date(),
            notes=str(step.get("notes", "")),
        ))
        item.current_step += 1
        item.last_action_at = utcnow()
        if item.current_step >= len(steps):
            item.status = "completed"
            item.next_action_at = None
        else:
            next_step = steps[item.current_step]
            item.next_action_at = utcnow() + timedelta(days=int(next_step.get("delay_days", 0)))
    record_audit(db, context, "advance", "agency_lead_enrollment", item.id)
    record_domain_event(
        db, context, "agency_lead_enrollment.advanced", "agency_lead_enrollment", item.id,
        {"current_step": item.current_step, "status": item.status},
    )
    db.commit()
    db.refresh(item)
    return item


@router.get("/tasks", response_model=list[AgencyTaskRead])
def list_tasks(
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    query = db.query(AgencyTask).filter(AgencyTask.organization_id == context.organization_id)
    if status:
        query = query.filter(AgencyTask.status == status)
    return query.order_by(AgencyTask.due_date.is_not(None), AgencyTask.due_date, AgencyTask.created_at.desc()).offset(offset).limit(limit).all()


@router.post("/tasks", response_model=AgencyTaskRead, status_code=201)
def create_task(
    payload: AgencyTaskCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire", "collaborateur")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    enforce_agency_task_limit(db, context.organization_id)
    _contact(db, context, payload.contact_id)
    if payload.opportunity_id is not None and not db.query(AgencyOpportunity).filter_by(
        id=payload.opportunity_id, organization_id=context.organization_id,
    ).first():
        raise HTTPException(404, "Opportunité agence introuvable.")
    if payload.mandate_id is not None and not db.query(AgencyMandate).filter_by(
        id=payload.mandate_id, organization_id=context.organization_id,
    ).first():
        raise HTTPException(404, "Mandat agence introuvable.")
    item = AgencyTask(organization_id=context.organization_id, **payload.model_dump())
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "agency_task", item.id)
    record_domain_event(
        db, context, "agency_task.created", "agency_task", item.id,
        {"task_type": item.task_type, "priority": item.priority},
    )
    db.commit()
    db.refresh(item)
    return item


@router.patch("/tasks/{task_id}", response_model=AgencyTaskRead)
def update_task(
    task_id: int,
    payload: AgencyTaskCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire", "collaborateur")),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    item = db.query(AgencyTask).filter_by(id=task_id, organization_id=context.organization_id).first()
    if not item:
        raise HTTPException(404, "Tâche agence introuvable.")
    _contact(db, context, payload.contact_id)
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    record_audit(db, context, "update", "agency_task", item.id)
    db.commit()
    db.refresh(item)
    return item
