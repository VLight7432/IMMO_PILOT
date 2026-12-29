import json
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from ..database import get_db
from ..audit import record_audit
from ..entitlements import enforce_property_limit
from ..domain_events import record_domain_event
from ..models import Contract, Document, Expense, MaintenanceWorkOrder, Property, Site
from ..schemas import (
    BRANDS,
    ContractRead,
    DocumentRead,
    ExpenseRead,
    MaintenanceRead,
    PropertyCompletenessRead,
    PropertyCreate,
    PropertyDossierRead,
    PropertyRead,
    PropertyUpdate,
)
from ..property_completeness import compute_property_completeness
from ..tenancy import TenantContext, get_tenant_context, require_roles, site_scope
from ..config import settings

router = APIRouter(prefix="/api/v1/properties", tags=["properties"])
_last_geocoding_request = 0.0

@router.get("", response_model=list[PropertyRead])
def list_properties(
    brand: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    query = db.query(Property).filter(
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    )
    if brand:
        normalized = brand.upper()
        if normalized not in BRANDS:
            raise HTTPException(400, "Marque inconnue.")
        query = query.filter(Property.brand == normalized)
    return query.order_by(Property.created_at.desc()).offset(offset).limit(limit).all()


@router.get("/map")
def property_map(
    brand: str | None = Query(default=None),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    query = db.query(Property).filter(
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    )
    if brand:
        normalized = brand.upper()
        if normalized not in BRANDS:
            raise HTTPException(400, "Marque inconnue.")
        query = query.filter(Property.brand == normalized)
    return [
        {
            "id": item.id,
            "name": item.name,
            "address": item.address,
            "city": item.city,
            "map_url": f"https://www.openstreetmap.org/search?query={item.address}, {item.city}, {item.country}".replace(" ", "%20"),
        }
        for item in query.order_by(Property.name).all()
    ]


@router.get("/geocode")
def geocode_address(
    query: str = Query(min_length=3, max_length=255),
    context: TenantContext = Depends(get_tenant_context),
):
    """Resolve an address on demand without retaining the submitted address."""
    del context
    if settings.geocoding_provider.lower() != "osm":
        raise HTTPException(503, "Le fournisseur de géocodage n'est pas configuré.")
    global _last_geocoding_request
    now = time.monotonic()
    wait = settings.geocoding_min_interval_seconds - (now - _last_geocoding_request)
    if wait > 0:
        raise HTTPException(429, "Trop de demandes de géocodage. Réessayez plus tard.")
    _last_geocoding_request = now
    request = Request(
        f"https://nominatim.openstreetmap.org/search?format=jsonv2&limit=5&q={quote(query)}",
        headers={"User-Agent": settings.geocoding_user_agent},
    )
    try:
        with urlopen(request, timeout=settings.geocoding_timeout_seconds) as response:
            results = json.load(response)
    except Exception as error:
        raise HTTPException(502, "Le géocodage est momentanément indisponible.") from error
    return [
        {
            "display_name": item.get("display_name", ""),
            "latitude": float(item["lat"]),
            "longitude": float(item["lon"]),
            "osm_type": item.get("osm_type"),
            "osm_id": item.get("osm_id"),
        }
        for item in results
        if item.get("lat") and item.get("lon")
    ]


@router.get("/{property_id}", response_model=PropertyRead)
def get_property(property_id: int, context: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    item = db.query(Property).filter(
        Property.id == property_id,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Bien immobilier introuvable.")
    return item

@router.get("/{property_id}/completeness", response_model=PropertyCompletenessRead)
def get_property_completeness(
    property_id: int,
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    item = db.query(Property).filter(
        Property.id == property_id,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Bien immobilier introuvable.")
    return compute_property_completeness(item)


@router.get("/{property_id}/dossier", response_model=PropertyDossierRead)
def get_property_dossier(
    property_id: int,
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    item = db.query(Property).filter(
        Property.id == property_id,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Bien immobilier introuvable.")

    return {
        "property": item,
        "completeness": compute_property_completeness(item),
        "contracts": db.query(Contract).filter(
            Contract.property_id == property_id,
            Contract.organization_id == context.organization_id,
        ).order_by(Contract.end_date.asc().nullslast()).all(),
        "documents": db.query(Document).filter(
            Document.property_id == property_id,
            Document.organization_id == context.organization_id,
            Document.deleted_at.is_(None),
        ).order_by(Document.created_at.desc()).all(),
        "expenses": db.query(Expense).filter(
            Expense.property_id == property_id,
            Expense.organization_id == context.organization_id,
        ).order_by(Expense.expense_date.desc()).all(),
        "maintenance": db.query(MaintenanceWorkOrder).filter(
            MaintenanceWorkOrder.property_id == property_id,
            MaintenanceWorkOrder.organization_id == context.organization_id,
        ).order_by(MaintenanceWorkOrder.created_at.desc()).all(),
    }


@router.post("", response_model=PropertyRead, status_code=201)
def create_property(
    payload: PropertyCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    data = payload.model_dump()
    data["brand"] = data["brand"].upper()
    if data["brand"] not in BRANDS:
        raise HTTPException(400, "La marque doit être PUBLIC, BUSINESS, HOME ou AGENCY.")
    if context.site_id is not None and data.get("site_id") != context.site_id:
        raise HTTPException(403, "Accès refusé à ce périmètre.")
    if data.get("site_id") is not None and not db.query(Site).filter(
        Site.id == data["site_id"],
        Site.organization_id == context.organization_id,
    ).first():
        raise HTTPException(404, "Site introuvable dans cette organisation.")
    enforce_property_limit(db, context.organization_id)
    item = Property(**data, organization_id=context.organization_id)
    db.add(item)
    db.flush()
    record_audit(db, context, "create", "property", details={"name": item.name})
    record_domain_event(
        db, context, "property.created", "property", item.id,
        {"brand": item.brand, "name": item.name},
    )
    db.commit()
    db.refresh(item)
    return item

@router.patch("/{property_id}", response_model=PropertyRead)
def update_property(
    property_id: int,
    payload: PropertyUpdate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(Property).filter(
        Property.id == property_id,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Bien immobilier introuvable.")
    data = payload.model_dump(exclude_unset=True)
    if "brand" in data and data["brand"] is not None:
        data["brand"] = data["brand"].upper()
    if data.get("brand") is not None and data["brand"] not in BRANDS:
        raise HTTPException(400, "La marque doit être PUBLIC, BUSINESS, HOME ou AGENCY.")
    target_site_id = data.get("site_id", item.site_id)
    if context.site_id is not None and target_site_id != context.site_id:
        raise HTTPException(403, "Accès refusé à ce périmètre.")
    for key, value in data.items():
        setattr(item, key, value)
    record_audit(db, context, "update", "property", item.id)
    db.commit()
    db.refresh(item)
    return item

@router.delete("/{property_id}", status_code=204)
def archive_property(
    property_id: int,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(Property).filter(
        Property.id == property_id,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    ).first()
    if not item:
        raise HTTPException(404, "Bien immobilier introuvable.")
    item.archived = True
    item.status = "archived"
    record_audit(db, context, "archive", "property", item.id)
    db.commit()
