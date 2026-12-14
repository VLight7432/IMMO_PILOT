from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    AgencyAppointment,
    AgencyListing,
    AgencyListingPublication,
    AgencyOpportunity,
    AgencyTask,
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
    opportunities = db.query(AgencyOpportunity).filter(
        AgencyOpportunity.organization_id == context.organization_id,
    ).all()
    appointments = db.query(AgencyAppointment).filter(
        AgencyAppointment.organization_id == context.organization_id,
    ).all()
    listings = db.query(AgencyListing).filter(
        AgencyListing.organization_id == context.organization_id,
    ).all()
    publications = db.query(AgencyListingPublication).join(AgencyListing).filter(
        AgencyListing.organization_id == context.organization_id,
    ).all()
    tasks = db.query(AgencyTask).filter(
        AgencyTask.organization_id == context.organization_id,
    ).all()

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

    charges = db.query(RentCharge).filter(
        RentCharge.organization_id == context.organization_id,
        RentCharge.status != "void",
    ).all()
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
