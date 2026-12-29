from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Contract, Document, Property
from ..schemas import AlertRead
from ..tenancy import TenantContext, get_tenant_context

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


@router.get("", response_model=list[AlertRead])
def list_alerts(
    days: int = Query(default=90, ge=1, le=730),
    page_limit: int = Query(default=100, ge=1, le=500, alias="limit"),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    expiry_date = date.today() + timedelta(days=days)
    today = date.today()
    contracts = db.query(Contract).join(Property).filter(
        Contract.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        Contract.status == "active",
        Contract.end_date.is_not(None),
        Contract.end_date <= expiry_date,
    ).order_by(Contract.end_date.asc()).offset(offset).limit(page_limit).all()
    alerts = [
        AlertRead(
            kind="contract_expiry",
            title="Échéance contractuelle proche",
            severity="warning" if contract.end_date >= date.today() else "critical",
            property_id=contract.property_id,
            contract_id=contract.id,
            due_date=contract.end_date,
            message=f"{contract.contract_type} {contract.reference or contract.supplier or ''} arrive à échéance le {contract.end_date.isoformat()}.",
        )
        for contract in contracts
    ]
    documents = db.query(Document).join(Property, Document.property_id == Property.id).filter(
        Document.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        Document.deleted_at.is_(None),
        Document.retention_until.is_not(None),
        Document.retention_until <= expiry_date,
    ).order_by(Document.retention_until.asc()).all()
    alerts.extend(
        AlertRead(
            kind="document_retention",
            title="Rétention documentaire à vérifier",
            severity="warning" if document.retention_until >= today else "critical",
            property_id=document.property_id,
            due_date=document.retention_until,
            message=f"Le document {document.filename} atteint sa date de rétention le {document.retention_until.isoformat()}.",
        )
        for document in documents
    )
    alerts.sort(key=lambda alert: alert.due_date or expiry_date)
    return alerts[offset:offset + page_limit]
