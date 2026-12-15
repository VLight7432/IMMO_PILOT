from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Property, Site
from ..schemas import PropertyRead, SiteRead
from ..tenancy import TenantContext, get_tenant_context

router = APIRouter(prefix="/api/v1/sites", tags=["sites"])


@router.get("/{site_id}", response_model=SiteRead)
def get_site(
    site_id: int,
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    site = db.query(Site).filter(
        Site.id == site_id,
        Site.organization_id == context.organization_id,
        Site.is_active.is_(True),
    ).first()
    if not site:
        raise HTTPException(404, "Site introuvable.")
    return site


@router.get("/{site_id}/properties", response_model=list[PropertyRead])
def site_properties(
    site_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    if context.site_id and context.site_id != site_id:
        raise HTTPException(403, "Accès refusé à ce périmètre.")
    return db.query(Property).filter(
        Property.site_id == site_id,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
    ).offset(offset).limit(limit).all()
