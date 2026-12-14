from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from .models import AgencyTask, Document, Membership, Organization, Property, Subscription


PLAN_LIMITS: dict[str, dict[str, int | None]] = {
    # Keep the legacy trial behavior unlimited; named commercial plans carry quotas.
    "free": {"max_properties": None, "max_users": None, "max_storage_mb": None, "max_agency_tasks": None},
    "pro": {"max_properties": 250, "max_users": 20, "max_storage_mb": 5120, "max_agency_tasks": 0},
    "public-essential": {"max_properties": 50, "max_users": 5, "max_storage_mb": 1024, "max_agency_tasks": 0},
    "public-standard": {"max_properties": 250, "max_users": 20, "max_storage_mb": 5120, "max_agency_tasks": 0},
    "public-advanced": {"max_properties": 1000, "max_users": 100, "max_storage_mb": 20480, "max_agency_tasks": 0},
    "public-enterprise": {"max_properties": None, "max_users": None, "max_storage_mb": None, "max_agency_tasks": 0},
    "business-starter": {"max_properties": 50, "max_users": 5, "max_storage_mb": 1024, "max_agency_tasks": 0},
    "business-pro": {"max_properties": 250, "max_users": 20, "max_storage_mb": 5120, "max_agency_tasks": 0},
    "business-advanced": {"max_properties": 1000, "max_users": 100, "max_storage_mb": 20480, "max_agency_tasks": 0},
    "business-enterprise": {"max_properties": None, "max_users": None, "max_storage_mb": None, "max_agency_tasks": 0},
    "agency-starter": {"max_properties": 100, "max_users": 5, "max_storage_mb": 2048, "max_agency_tasks": 100},
    "agency-pro": {"max_properties": 500, "max_users": 25, "max_storage_mb": 10240, "max_agency_tasks": 1000},
    "agency-enterprise": {"max_properties": None, "max_users": None, "max_storage_mb": None, "max_agency_tasks": None},
    "home-free": {"max_properties": 1, "max_users": 1, "max_storage_mb": 100, "max_agency_tasks": 0},
    "home-plus": {"max_properties": 5, "max_users": 1, "max_storage_mb": 512, "max_agency_tasks": 0},
    "home-premium": {"max_properties": 20, "max_users": 3, "max_storage_mb": 2048, "max_agency_tasks": 0},
    "home-investor": {"max_properties": 100, "max_users": 5, "max_storage_mb": 5120, "max_agency_tasks": 0},
}


def current_plan(db: Session, organization_id: int) -> str:
    subscription = db.query(Subscription).filter(
        Subscription.organization_id == organization_id,
    ).first()
    return subscription.plan if subscription else "free"


def limits_for(db: Session, organization_id: int) -> dict[str, int | None]:
    return PLAN_LIMITS.get(current_plan(db, organization_id), PLAN_LIMITS["free"])


def enforce_property_limit(db: Session, organization_id: int) -> None:
    limit = limits_for(db, organization_id)["max_properties"]
    if limit is not None and db.query(Property).filter(
        Property.organization_id == organization_id,
        Property.archived.is_(False),
    ).count() >= limit:
        raise HTTPException(403, "La limite de biens de votre offre est atteinte.")


def enforce_agency_task_limit(db: Session, organization_id: int) -> None:
    limit = limits_for(db, organization_id)["max_agency_tasks"]
    if limit is not None and db.query(AgencyTask).filter(
        AgencyTask.organization_id == organization_id,
        AgencyTask.status != "completed",
    ).count() >= limit:
        raise HTTPException(403, "La limite de tâches ouvertes de votre offre est atteinte.")


def enforce_user_limit(db: Session, organization_id: int) -> None:
    limit = limits_for(db, organization_id)["max_users"]
    if limit is not None and db.query(Membership).filter(
        Membership.organization_id == organization_id,
        Membership.is_active.is_(True),
    ).count() >= limit:
        raise HTTPException(403, "La limite d’utilisateurs actifs de votre offre est atteinte.")


def enforce_storage_limit(db: Session, organization_id: int, incoming_bytes: int) -> None:
    limit_mb = limits_for(db, organization_id)["max_storage_mb"]
    if limit_mb is None:
        return
    used_bytes = db.query(func.coalesce(func.sum(Document.size_bytes), 0)).filter(
        Document.organization_id == organization_id,
        Document.deleted_at.is_(None),
    ).scalar() or 0
    if used_bytes + incoming_bytes > limit_mb * 1024 * 1024:
        raise HTTPException(403, "La capacité documentaire de votre offre est atteinte.")
