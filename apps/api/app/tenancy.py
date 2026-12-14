from dataclasses import dataclass
import json

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .auth import get_current_user
from .database import get_db
from .models import Membership, User


@dataclass(frozen=True)
class TenantContext:
    user: User
    organization_id: int
    role: str
    site_id: int | None
    permissions: frozenset[str]


def get_tenant_context(
    user: User = Depends(get_current_user),
    organization_header: str | None = Header(default=None, alias="X-Organization-ID"),
    db: Session = Depends(get_db),
) -> TenantContext:
    query = db.query(Membership).filter(
        Membership.user_id == user.id,
        Membership.is_active.is_(True),
    )
    memberships = query.all()
    if not memberships:
        raise HTTPException(403, "Aucune organisation active n'est associée à ce compte.")
    if organization_header:
        try:
            organization_id = int(organization_header)
        except ValueError as error:
            raise HTTPException(400, "X-Organization-ID doit être un entier.") from error
        membership = next((item for item in memberships if item.organization_id == organization_id), None)
        if not membership:
            raise HTTPException(403, "Accès refusé à cette organisation.")
    elif len(memberships) == 1:
        membership = memberships[0]
    else:
        raise HTTPException(400, "Sélectionnez une organisation avec X-Organization-ID.")
    try:
        permissions = frozenset(json.loads(membership.permissions or "[]"))
    except (TypeError, ValueError):
        permissions = frozenset()
    return TenantContext(
        user=user,
        organization_id=membership.organization_id,
        role=membership.role,
        site_id=membership.site_id,
        permissions=permissions,
    )


def require_roles(*roles: str):
    allowed = set(roles)

    def dependency(context: TenantContext = Depends(get_tenant_context)) -> TenantContext:
        if context.role not in allowed:
            raise HTTPException(403, "Droits insuffisants pour cette opération.")
        return context

    return dependency


def require_permissions(*permissions: str):
    required = set(permissions)

    def dependency(context: TenantContext = Depends(get_tenant_context)) -> TenantContext:
        if context.role == "administrateur" or required.issubset(context.permissions):
            return context
        raise HTTPException(403, "Permissions insuffisantes pour cette opération.")
    return dependency


def site_scope(context: TenantContext, site_column):
    """Return a SQLAlchemy predicate enforcing a membership site scope."""
    return True if context.site_id is None else site_column == context.site_id
