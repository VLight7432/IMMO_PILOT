from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
import json
import httpx

from pathlib import Path

from ..config import settings
from ..models import (
    AccessToken, AccountingConnector, AgencyAppointment, AgencyComparable, AgencyComplianceCheck,
    AgencyContact, AgencyEstimate, AgencyLeadEnrollment, AgencyLeadSequence, AgencyListing,
    AgencyListingPublication, AgencyMandate, AgencyOpportunity, AgencySignatureEnvelope,
    AgencySignatureRecipient, AgencyTask, AuditLog, BankTransaction, BusinessCost, Contract,
    ConnectorIdempotencyKey, Document, DomainEvent, EnergyReading, Expense, ExpenseCategory,
    ExchangeRate, Lease, Loan, MaintenanceWorkOrder, Membership, Organization,
    PasswordResetToken, Property, Recommendation, RentCharge, RentPayment, Scenario, ServiceRequest,
    Site, Subscription, User,
)
from ..schemas import BRANDS, MembershipCreate, MembershipRead, MembershipUpdate, OrganizationCreate, OrganizationRead, SiteCreate, SiteRead, SiteUpdate
from ..audit import record_audit
from ..entitlements import enforce_user_limit
from ..tenancy import TenantContext, get_tenant_context, require_roles

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])


def _delete_organization_data(db: Session, organization_id: int) -> None:
    charge_ids = [item.id for item in db.query(RentCharge.id).filter(RentCharge.organization_id == organization_id).all()]
    envelope_ids = [item.id for item in db.query(AgencySignatureEnvelope.id).filter(AgencySignatureEnvelope.organization_id == organization_id).all()]
    listing_ids = [item.id for item in db.query(AgencyListing.id).filter(AgencyListing.organization_id == organization_id).all()]
    if charge_ids:
        db.query(RentPayment).filter(RentPayment.charge_id.in_(charge_ids)).delete(synchronize_session=False)
        db.query(BankTransaction).filter(BankTransaction.matched_charge_id.in_(charge_ids)).update(
            {BankTransaction.matched_charge_id: None}, synchronize_session=False,
        )
    if envelope_ids:
        db.query(AgencySignatureRecipient).filter(AgencySignatureRecipient.envelope_id.in_(envelope_ids)).delete(synchronize_session=False)
    if listing_ids:
        db.query(AgencyListingPublication).filter(AgencyListingPublication.listing_id.in_(listing_ids)).delete(synchronize_session=False)
    documents = db.query(Document).filter(Document.organization_id == organization_id).all()
    for document in documents:
        if Path(document.storage_path).is_file():
            Path(document.storage_path).unlink(missing_ok=True)
        elif settings.supabase_url and settings.supabase_service_role_key:
            response = httpx.delete(
                f"{settings.supabase_url.rstrip('/')}/storage/v1/object/{settings.supabase_storage_bucket}",
                headers={
                    "Authorization": f"Bearer {settings.supabase_service_role_key}",
                    "apikey": settings.supabase_service_role_key,
                    "Content-Type": "application/json",
                },
                json={"prefixes": [document.storage_path]},
                timeout=10,
            )
            if response.status_code >= 300:
                raise HTTPException(502, "Échec de suppression du stockage documentaire.")
    for model in (
        Document, ServiceRequest, RentPayment, BankTransaction, RentCharge,
        AgencyLeadEnrollment, AgencyComplianceCheck, AgencySignatureEnvelope,
        AgencyListing, AgencyAppointment, AgencyTask, AgencyEstimate, AgencyComparable,
        AgencyMandate, AgencyOpportunity, AgencyContact, AgencyLeadSequence,
        ConnectorIdempotencyKey, AccountingConnector, DomainEvent, ExpenseCategory,
        BusinessCost, Lease, Loan, MaintenanceWorkOrder, EnergyReading, ExchangeRate,
        Expense, Contract, Recommendation, Scenario, Property, Site, Subscription,
        AuditLog, Membership,
    ):
        db.query(model).filter(model.organization_id == organization_id).delete(synchronize_session=False)


@router.get("", response_model=list[OrganizationRead])
def list_organizations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(Organization)
        .join(Membership)
        .filter(Membership.user_id == user.id, Membership.is_active.is_(True))
        .order_by(Organization.name.asc())
        .all()
    )


@router.post("", response_model=OrganizationRead, status_code=201)
def create_organization(
    payload: OrganizationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    brand = payload.brand.upper()
    if brand not in BRANDS:
        raise HTTPException(400, "Marque inconnue.")
    organization = Organization(name=payload.name.strip(), brand=brand)
    db.add(organization)
    db.flush()
    db.add(Membership(user_id=user.id, organization_id=organization.id, role="administrateur"))
    db.commit()
    db.refresh(organization)
    return organization


@router.delete("/{organization_id}", status_code=204)
def delete_organization(
    organization_id: int,
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    if context.organization_id != organization_id:
        raise HTTPException(403, "Accès refusé à cette organisation.")
    organization = db.query(Organization).filter(Organization.id == organization_id).first()
    if not organization:
        raise HTTPException(404, "Organisation introuvable.")
    _delete_organization_data(db, organization_id)
    db.delete(organization)
    db.commit()


@router.get("/{organization_id}/members", response_model=list[MembershipRead])
def list_members(
    organization_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = db.query(Membership).filter(
        Membership.organization_id == organization_id,
        Membership.user_id == user.id,
        Membership.is_active.is_(True),
    ).first()
    if not membership:
        raise HTTPException(403, "Accès refusé à cette organisation.")
    return db.query(Membership).filter(Membership.organization_id == organization_id).offset(offset).limit(limit).all()


@router.get("/{organization_id}/sites", response_model=list[SiteRead])
def list_sites(
    organization_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    if context.organization_id != organization_id:
        raise HTTPException(403, "Accès refusé à cette organisation.")
    return db.query(Site).filter(Site.organization_id == organization_id, Site.is_active.is_(True)).order_by(Site.name.asc()).offset(offset).limit(limit).all()


@router.post("/{organization_id}/sites", response_model=SiteRead, status_code=201)
def create_site(
    organization_id: int,
    payload: SiteCreate,
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    if context.organization_id != organization_id:
        raise HTTPException(403, "Accès refusé à cette organisation.")
    normalized_code = payload.code.strip().upper()
    if db.query(Site).filter(
        Site.organization_id == organization_id,
        Site.code == normalized_code,
        Site.is_active.is_(True),
    ).first():
        raise HTTPException(409, "Le code du site existe déjà dans cette organisation.")
    if payload.parent_id and not db.query(Site).filter(
        Site.id == payload.parent_id, Site.organization_id == organization_id, Site.is_active.is_(True)
    ).first():
        raise HTTPException(404, "Site parent introuvable.")
    site = Site(
        organization_id=organization_id,
        name=payload.name.strip(),
        code=normalized_code,
        site_type=payload.site_type.strip(),
        parent_id=payload.parent_id,
    )
    db.add(site)
    record_audit(db, context, "create", "site", details={"name": site.name})
    db.commit()
    db.refresh(site)
    return site


@router.patch("/{organization_id}/sites/{site_id}", response_model=SiteRead)
def update_site(
    organization_id: int,
    site_id: int,
    payload: SiteUpdate,
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    if context.organization_id != organization_id:
        raise HTTPException(403, "Accès refusé à cette organisation.")
    site = db.query(Site).filter(Site.id == site_id, Site.organization_id == organization_id, Site.is_active.is_(True)).first()
    if not site:
        raise HTTPException(404, "Site introuvable.")
    updates = payload.model_dump(exclude_unset=True)
    if "code" in updates:
        updates["code"] = updates["code"].strip().upper()
        if db.query(Site).filter(
            Site.organization_id == organization_id,
            Site.id != site_id,
            Site.code == updates["code"],
            Site.is_active.is_(True),
        ).first():
            raise HTTPException(409, "Le code du site existe déjà dans cette organisation.")
    if updates.get("parent_id") == site_id:
        raise HTTPException(400, "Un site ne peut pas être son propre parent.")
    if updates.get("parent_id") and not db.query(Site).filter(
        Site.id == updates["parent_id"],
        Site.organization_id == organization_id,
        Site.is_active.is_(True),
    ).first():
        raise HTTPException(404, "Site parent introuvable.")
    parent_id = updates.get("parent_id", site.parent_id)
    visited: set[int] = set()
    while parent_id is not None:
        if parent_id in visited:
            raise HTTPException(400, "La hiérarchie des sites est invalide.")
        visited.add(parent_id)
        if parent_id == site_id:
            raise HTTPException(400, "La hiérarchie ne peut pas former une boucle.")
        parent = db.query(Site).filter(Site.id == parent_id, Site.organization_id == organization_id).first()
        parent_id = parent.parent_id if parent else None
    for key, value in updates.items():
        setattr(site, key, value.strip() if isinstance(value, str) else value)
    record_audit(db, context, "update", "site", site.id)
    db.commit()
    db.refresh(site)
    return site


@router.delete("/{organization_id}/sites/{site_id}", status_code=204)
def deactivate_site(
    organization_id: int,
    site_id: int,
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    if context.organization_id != organization_id:
        raise HTTPException(403, "Accès refusé à cette organisation.")
    site = db.query(Site).filter(Site.id == site_id, Site.organization_id == organization_id, Site.is_active.is_(True)).first()
    if not site:
        raise HTTPException(404, "Site introuvable.")
    site.is_active = False
    record_audit(db, context, "deactivate", "site", site.id)
    db.commit()


@router.post("/{organization_id}/members", response_model=MembershipRead, status_code=201)
def invite_member(
    organization_id: int,
    payload: MembershipCreate,
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    if context.organization_id != organization_id:
        raise HTTPException(403, "Accès refusé à cette organisation.")
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user:
        raise HTTPException(404, "L’utilisateur doit d’abord créer son compte.")
    if payload.role not in {"administrateur", "gestionnaire", "analyste", "collaborateur", "lecteur", "utilisateur personnel"}:
        raise HTTPException(400, "Rôle inconnu.")
    if payload.site_id and not db.query(Site).filter(
        Site.id == payload.site_id, Site.organization_id == organization_id, Site.is_active.is_(True)
    ).first():
        raise HTTPException(404, "Périmètre de site introuvable.")
    existing = db.query(Membership).filter(
        Membership.organization_id == organization_id,
        Membership.user_id == user.id,
    ).first()
    if existing:
        existing.is_active = True
        existing.role = payload.role
        existing.site_id = payload.site_id
        existing.permissions = json.dumps(payload.permissions)
        db.commit()
        db.refresh(existing)
        return existing
    enforce_user_limit(db, organization_id)
    membership = Membership(
        organization_id=organization_id,
        user_id=user.id,
        site_id=payload.site_id,
        role=payload.role,
        permissions=json.dumps(payload.permissions),
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership


@router.patch("/{organization_id}/members/{membership_id}", response_model=MembershipRead)
def update_member_role(
    organization_id: int,
    membership_id: int,
    payload: MembershipUpdate,
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    if context.organization_id != organization_id:
        raise HTTPException(403, "Accès refusé à cette organisation.")
    membership = db.query(Membership).filter(
        Membership.id == membership_id,
        Membership.organization_id == organization_id,
    ).first()
    if not membership:
        raise HTTPException(404, "Membre introuvable.")
    if payload.site_id and not db.query(Site).filter(
        Site.id == payload.site_id, Site.organization_id == organization_id, Site.is_active.is_(True)
    ).first():
        raise HTTPException(404, "Périmètre de site introuvable.")
    membership.role = payload.role
    membership.site_id = payload.site_id
    membership.permissions = json.dumps(payload.permissions)
    db.commit()
    db.refresh(membership)
    return membership


@router.delete("/{organization_id}/members/{membership_id}", status_code=204)
def deactivate_member(
    organization_id: int,
    membership_id: int,
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    if context.organization_id != organization_id:
        raise HTTPException(403, "Accès refusé à cette organisation.")
    membership = db.query(Membership).filter(
        Membership.id == membership_id,
        Membership.organization_id == organization_id,
        Membership.is_active.is_(True),
    ).first()
    if not membership:
        raise HTTPException(404, "Membre introuvable.")
    if membership.user_id == context.user.id:
        raise HTTPException(400, "Un administrateur ne peut pas désactiver son propre accès.")
    membership.is_active = False
    record_audit(db, context, "deactivate", "membership", membership.id)
    db.commit()
