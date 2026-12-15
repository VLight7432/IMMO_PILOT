from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session
from sqlalchemy.orm import aliased

from ..database import get_db
from ..models import (
    AgencyAppointment,
    AgencyListing,
    AgencyListingPublication,
    AgencyMandate,
    AgencyOpportunity,
    AgencyTask,
    Lease,
    Property,
    RentCharge,
    RentPayment,
)
from ..routers.agency import _agency_context
from ..tenancy import TenantContext, get_tenant_context

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


@router.get("/agency", response_model=dict[str, object])
def agency_analytics(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    _agency_context(context, db)
    opportunity_query = db.query(AgencyOpportunity).filter(
        AgencyOpportunity.organization_id == context.organization_id,
    )
    appointment_query = db.query(AgencyAppointment).filter(
        AgencyAppointment.organization_id == context.organization_id,
    )
    listing_query = db.query(AgencyListing).filter(
        AgencyListing.organization_id == context.organization_id,
    )
    if context.site_id is not None:
        opportunity_query = opportunity_query.join(Property, AgencyOpportunity.property_id == Property.id).filter(Property.site_id == context.site_id)
        appointment_query = appointment_query.join(Property, AgencyAppointment.property_id == Property.id).filter(Property.site_id == context.site_id)
        listing_query = listing_query.join(Property, AgencyListing.property_id == Property.id).filter(Property.site_id == context.site_id)
    opportunities = opportunity_query.all()
    appointments = appointment_query.all()
    listings = listing_query.all()
    publications_query = db.query(AgencyListingPublication).join(AgencyListing).filter(
        AgencyListing.organization_id == context.organization_id,
    )
    if context.site_id is not None:
        publications_query = publications_query.join(
            Property, AgencyListing.property_id == Property.id,
        ).filter(Property.site_id == context.site_id)
    publications = publications_query.all()
    task_query = db.query(AgencyTask).filter(
        AgencyTask.organization_id == context.organization_id,
    )
    if context.site_id is not None:
        opportunity = aliased(AgencyOpportunity)
        mandate = aliased(AgencyMandate)
        opportunity_property = aliased(Property)
        mandate_property = aliased(Property)
        task_query = task_query.join(
            opportunity, AgencyTask.opportunity_id == opportunity.id, isouter=True,
        ).join(
            mandate, AgencyTask.mandate_id == mandate.id, isouter=True,
        ).join(
            opportunity_property, opportunity.property_id == opportunity_property.id, isouter=True,
        ).join(
            mandate_property, mandate.property_id == mandate_property.id, isouter=True,
        ).filter(or_(
            opportunity_property.site_id == context.site_id,
            mandate_property.site_id == context.site_id,
        ))
    tasks = task_query.all()

    if start_date:
        opportunities = [item for item in opportunities if item.created_at.date() >= start_date]
        appointments = [item for item in appointments if item.starts_at.date() >= start_date]
        listings = [item for item in listings if item.created_at.date() >= start_date]
        tasks = [item for item in tasks if item.created_at.date() >= start_date]
    if end_date:
        opportunities = [item for item in opportunities if item.created_at.date() <= end_date]
        appointments = [item for item in appointments if item.starts_at.date() <= end_date]
        listings = [item for item in listings if item.created_at.date() <= end_date]
        tasks = [item for item in tasks if item.created_at.date() <= end_date]

    won = [item for item in opportunities if item.stage.lower() in {"won", "closed_won", "signed"}]
    published = [item for item in publications if item.status == "published"]
    open_tasks = [item for item in tasks if item.status not in {"completed", "cancelled"}]
    overdue_tasks = [item for item in open_tasks if item.due_date and item.due_date < date.today()]
    completed_visits = [item for item in appointments if item.status == "completed"]
    no_show_visits = [item for item in appointments if item.status == "no_show"]
    pipeline = sum(float(item.amount or 0) for item in opportunities)
    weighted_pipeline = sum(float(item.amount or 0) * (item.probability or 0) / 100 for item in opportunities)

    charges_query = db.query(RentCharge).filter(
        RentCharge.organization_id == context.organization_id,
        RentCharge.status != "void",
    )
    if context.site_id is not None:
        charges_query = charges_query.join(Lease, RentCharge.lease_id == Lease.id).join(
            Property, Lease.property_id == Property.id,
        ).filter(Property.site_id == context.site_id)
    charges = charges_query.all()
    payments = db.query(RentPayment).filter(
        RentPayment.organization_id == context.organization_id,
        RentPayment.status == "confirmed",
    ).all()
    charge_total = sum(item.total_amount for item in charges)
    payment_total = sum(item.amount for item in payments if item.charge_id in {charge.id for charge in charges})

    return {
        "period": {"start": start_date, "end": end_date},
        "sales": {
            "opportunities": len(opportunities),
            "won": len(won),
            "conversion_rate": round(len(won) / len(opportunities) * 100, 2) if opportunities else 0,
            "pipeline_amount": round(pipeline, 2),
            "weighted_pipeline_amount": round(weighted_pipeline, 2),
        },
        "visits": {
            "total": len(appointments),
            "completed": len(completed_visits),
            "no_show": len(no_show_visits),
            "no_show_rate": round(len(no_show_visits) / len(appointments) * 100, 2) if appointments else 0,
        },
        "listings": {
            "total": len(listings),
            "published_publications": len(published),
            "publication_success_rate": round(len(published) / len(publications) * 100, 2) if publications else 0,
        },
        "operations": {
            "open_tasks": len(open_tasks),
            "overdue_tasks": len(overdue_tasks),
        },
        "rental": {
            "billed_total": round(charge_total, 2),
            "collected_total": round(payment_total, 2),
            "collection_rate": round(payment_total / charge_total * 100, 2) if charge_total else 0,
        },
    }
