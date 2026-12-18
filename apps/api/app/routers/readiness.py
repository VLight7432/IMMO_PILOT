from pathlib import Path
from time import perf_counter
from datetime import date, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..config import settings
from ..time_utils import utcnow
from ..database import get_db
from ..models import AuditLog, Document, Property, RentCharge
from ..tenancy import TenantContext, get_tenant_context

router = APIRouter(prefix="/api/v1/operations", tags=["operations"])


@router.get("/observability", response_model=dict[str, object])
def observability(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    organization_id = context.organization_id
    property_count = db.query(func.count(Property.id)).filter(
        Property.organization_id == organization_id,
        Property.archived.is_(False),
    ).scalar() or 0
    document_count = db.query(func.count(Document.id)).filter(
        Document.organization_id == organization_id,
        Document.deleted_at.is_(None),
    ).scalar() or 0
    audit_count = db.query(func.count(AuditLog.id)).filter(
        AuditLog.organization_id == organization_id,
    ).scalar() or 0
    overdue_count = db.query(func.count(RentCharge.id)).filter(
        RentCharge.organization_id == organization_id,
        RentCharge.status == "overdue",
    ).scalar() or 0
    return {
        "generated_at": utcnow(),
        "organization_id": organization_id,
        "data": {
            "active_properties": property_count,
            "active_documents": document_count,
            "audit_events": audit_count,
            "overdue_rent_charges": overdue_count,
        },
        "freshness": {
            "audit_logging": audit_count > 0,
            "overdue_queue_empty": overdue_count == 0,
            "last_checked": date.today(),
        },
        "disclaimer": "Indicateurs internes de supervision ; ils ne remplacent pas un outil APM ou une procédure de sauvegarde.",
    }


@router.get("/compliance-readiness", response_model=dict[str, object])
def compliance_readiness(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    audit_count = db.query(func.count(AuditLog.id)).filter(
        AuditLog.organization_id == context.organization_id,
    ).scalar() or 0
    checks = {
        "audit_trail": {
            "ready": audit_count > 0,
            "label": "Journalisation des actions",
            "evidence": f"{audit_count} événement(s) d'audit",
        },
        "personal_data_export": {
            "ready": True,
            "label": "Export des données personnelles",
            "evidence": "Parcours d'export disponible dans les paramètres",
        },
        "personal_data_erasure": {
            "ready": True,
            "label": "Suppression des données personnelles",
            "evidence": "Parcours de suppression disponible dans les paramètres",
        },
        "document_retention": {
            "ready": True,
            "label": "Rétention documentaire",
            "evidence": "Date de rétention et purge contrôlée disponibles",
        },
        "backup_restore": {
            "ready": settings.backup_restore_tested,
            "label": "Sauvegarde et restauration testées",
            "evidence": "Validation manuelle requise" if not settings.backup_restore_tested else "Test déclaré réussi",
        },
        "rgpd_policy": {
            "ready": bool(settings.rgpd_policy_version),
            "label": "Politique RGPD versionnée",
            "evidence": settings.rgpd_policy_version or "Version de politique non configurée",
        },
        "security_contact": {
            "ready": bool(settings.security_contact),
            "label": "Contact sécurité déclaré",
            "evidence": settings.security_contact or "Contact sécurité non configuré",
        },
    }
    limitations = [
        "Cette synthèse ne constitue pas une certification juridique ou RGPD.",
        "La restauration doit être testée sur un environnement contrôlé avant la production.",
    ]
    return {
        "overall_ready": all(item["ready"] for item in checks.values()),
        "checks": checks,
        "limitations": limitations,
    }


@router.get("/integrations", response_model=dict[str, object])
def integrations(context: TenantContext = Depends(get_tenant_context)):
    del context
    def provider_status(name: str, provider: str, api_url: str, manual_ready: bool = False) -> dict[str, object]:
        configured = bool(api_url) or (manual_ready and provider == "manual")
        return {
            "provider": provider,
            "configured": configured,
            "mode": "live" if api_url else ("manual" if manual_ready else "unconfigured"),
            "name": name,
        }

    return {
        "esignature": provider_status("Signature électronique", settings.esign_provider, settings.esign_api_url, True),
        "listing_distribution": provider_status("Diffusion des annonces", settings.listing_provider, settings.listing_api_url, True),
        "messaging": provider_status("E-mail et SMS", settings.messaging_provider, settings.messaging_api_url),
        "open_banking": provider_status("Open Banking", settings.open_banking_provider, settings.open_banking_api_url, settings.open_banking_provider == "csv"),
        "accounting": {
            "provider": "sage",
            "configured": bool(settings.sage_client_id and settings.sage_client_secret),
            "mode": "live" if settings.sage_sync_enabled else "dry_run",
            "name": "Comptabilité / ERP",
        },
    }


@router.get("/readiness", response_model=dict[str, object])
def readiness(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    del context
    checks: dict[str, dict[str, object]] = {}
    database_started = perf_counter()
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = {
            "ready": True,
            "label": "Base de données",
            "latency_ms": round((perf_counter() - database_started) * 1000, 2),
        }
    except SQLAlchemyError:
        checks["database"] = {"ready": False, "label": "Base de données"}
    try:
        db.execute(text("SELECT version_num FROM alembic_version LIMIT 1"))
        checks["migrations"] = {"ready": True, "label": "Migrations de schéma"}
    except SQLAlchemyError:
        checks["migrations"] = {
            "ready": settings.app_env.lower() not in {"production", "prod"},
            "label": "Migrations de schéma",
        }
    checks["authentication"] = {
        "ready": bool(settings.auth0_domain),
        "label": "Authentification externe",
    }
    storage_ready = (
        settings.document_storage_provider.lower() == "supabase"
        and bool(settings.supabase_url and settings.supabase_service_role_key)
    ) if settings.app_env.lower() in {"production", "prod"} else (
        settings.document_storage_provider.lower() == "local"
        or bool(settings.supabase_url and settings.supabase_service_role_key)
    )
    checks["document_storage"] = {
        "ready": storage_ready,
        "label": "Stockage documentaire privé",
    }
    local_storage_path = Path(settings.document_storage_path)
    if settings.document_storage_provider.lower() == "local":
        try:
            local_storage_path.mkdir(parents=True, exist_ok=True)
            probe = local_storage_path / ".readiness-probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            checks["local_storage_write"] = {"ready": True, "label": "Écriture du stockage local"}
        except OSError:
            checks["local_storage_write"] = {"ready": False, "label": "Écriture du stockage local"}
    else:
        checks["local_storage_write"] = {"ready": True, "label": "Écriture du stockage local", "skipped": True}
    checks["antivirus"] = {
        "ready": settings.app_env.lower() not in {"production", "prod"} or bool(settings.antivirus_command),
        "label": "Contrôle antivirus documentaire",
    }
    checks["stripe"] = {
        "ready": bool(settings.stripe_secret_key and settings.stripe_price_ids),
        "label": "Facturation Stripe",
    }
    checks["sage"] = {
        "ready": bool(
            settings.sage_client_id
            and settings.sage_client_secret
            and settings.sage_redirect_uri
            and settings.sage_authorization_url
            and settings.sage_token_url
        ),
        "label": "Connecteur Sage",
    }
    checks["production_configuration"] = {
        "ready": settings.app_env.lower() not in {"production", "prod"} or bool(
            settings.supabase_db_url
            and settings.stripe_secret_key
            and settings.stripe_webhook_secret
            and settings.stripe_price_ids
        ),
        "label": "Configuration de production",
    }
    checks["cors_policy"] = {
        "ready": settings.app_env.lower() not in {"production", "prod"} or (
            "*" not in settings.allowed_origins
            and all(not origin.startswith("http://localhost") for origin in settings.allowed_origins)
        ),
        "label": "Politique CORS de production",
    }
    checks["reset_token_safety"] = {
        "ready": settings.app_env.lower() not in {"production", "prod"} or not settings.expose_reset_tokens,
        "label": "Protection des jetons de réinitialisation",
    }
    return {
        "overall_ready": all(
            item["ready"]
            for key, item in checks.items()
            if key in {
                "database", "migrations", "authentication", "document_storage", "local_storage_write",
                "antivirus", "production_configuration", "cors_policy", "reset_token_safety",
            }
        ),
        "checks": checks,
    }
