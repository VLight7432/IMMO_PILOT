import logging
from time import perf_counter
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session
from .config import settings
from .database import Base, engine, ensure_legacy_columns
from .database import get_db
from . import models
from .routers import properties, expenses, dashboard, contracts, recommendations, auth, organizations, imports, exports, alerts, documents, subscriptions, sites, finance, scenarios, billing, operations, business, audit, comparators, accounting, agency, readiness, events, rental_ledger, bank_reconciliation, analytics, portals, stakeholders

logger = logging.getLogger(__name__)

def validate_production_settings() -> None:
    if settings.app_env.lower() not in {"production", "prod"}:
        return
    errors = []
    if settings.database_url.startswith("sqlite") and not settings.supabase_db_url:
        errors.append("DATABASE_URL/SUPABASE_DB_URL doit pointer vers PostgreSQL")
    if not settings.auth0_domain and not settings.supabase_url:
        errors.append("AUTH0_DOMAIN ou SUPABASE_URL doit être configuré")
    if not settings.antivirus_command:
        errors.append("ANTIVIRUS_COMMAND doit être configuré")
    private_storage = (
        settings.document_storage_provider.lower() == "supabase"
        and bool(settings.supabase_url and settings.supabase_service_role_key)
    )
    if not private_storage:
        errors.append("un stockage documentaire privé doit être configuré")
    if not settings.backup_restore_tested:
        errors.append("BACKUP_RESTORE_TESTED doit être activé après un test réel")
    if errors:
        raise RuntimeError("Configuration production incomplète: " + "; ".join(errors))


validate_production_settings()

if settings.app_env == "development" and not settings.supabase_db_url and settings.database_url.startswith("sqlite"):
    Base.metadata.create_all(bind=engine)
    ensure_legacy_columns()

app = FastAPI(
    title="IMMO-PILOT API",
    version="0.1.0",
    description="API MVP du socle commun IMMO-PILOT.",
)


@app.exception_handler(OperationalError)
def database_error_handler(request: Request, exception):
    logger.exception("Database operation failed", exc_info=exception)
    return JSONResponse(
        status_code=503,
        content={"detail": "Base de données indisponible. Vérifiez la configuration Supabase de l'API."},
        headers={"X-Request-ID": getattr(request.state, "request_id", str(uuid4()))},
    )


@app.exception_handler(Exception)
def unhandled_error_handler(request: Request, exception):
    request_id = getattr(request.state, "request_id", str(uuid4()))
    logger.exception("Unhandled API error request_id=%s", request_id, exc_info=exception)
    return JSONResponse(
        status_code=500,
        content={"detail": "Erreur interne du serveur.", "request_id": request_id},
        headers={"X-Request-ID": request_id, **_cors_headers(request)},
    )


def _cors_headers(request: Request) -> dict[str, str]:
    origin = request.headers.get("Origin", "").strip()
    if origin not in settings.allowed_origins:
        return {}
    return {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Credentials": "true",
        "Vary": "Origin",
    }

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Accept", "Authorization", "Content-Type", "X-Organization-ID"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    started_at = perf_counter()
    request_id = request.headers.get("X-Request-ID", "").strip()
    if not request_id or len(request_id) > 128:
        request_id = str(uuid4())
    request.state.request_id = request_id
    try:
        response = await call_next(request)
    except Exception as exception:
        logger.exception("Unhandled middleware error request_id=%s", request_id, exc_info=exception)
        response = JSONResponse(
            status_code=500,
            content={"detail": "Erreur interne du serveur.", "request_id": request_id},
            headers={"X-Request-ID": request_id, **_cors_headers(request)},
        )
    response.headers["X-Request-ID"] = request_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    logger.info(
        "http_request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": round((perf_counter() - started_at) * 1000, 2),
        },
    )
    return response

app.include_router(properties.router)
app.include_router(expenses.router)
app.include_router(dashboard.router)
app.include_router(contracts.router)
app.include_router(recommendations.router)
app.include_router(auth.router)
app.include_router(organizations.router)
app.include_router(imports.router)
app.include_router(exports.router)
app.include_router(alerts.router)
app.include_router(documents.router)
app.include_router(subscriptions.router)
app.include_router(sites.router)
app.include_router(finance.router)
app.include_router(scenarios.router)
app.include_router(billing.router)
app.include_router(operations.router)
app.include_router(business.router)
app.include_router(audit.router)
app.include_router(comparators.router)
app.include_router(accounting.router)
app.include_router(agency.router)
app.include_router(readiness.router)
app.include_router(events.router)
app.include_router(rental_ledger.router)
app.include_router(bank_reconciliation.router)
app.include_router(analytics.router)
app.include_router(portals.router)
app.include_router(stakeholders.router)

@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "immopilot-api", "version": "0.1.0"}


@app.get("/ready", tags=["system"])
def readiness(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        logger.warning("Readiness database check failed: %s", type(error).__name__)
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "service": "immopilot-api"},
        )
    return {"status": "ready", "service": "immopilot-api", "version": "0.1.0"}
