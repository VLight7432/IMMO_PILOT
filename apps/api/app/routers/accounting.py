import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..audit import record_audit
from ..config import settings
from ..database import get_db
from ..models import AccountingConnector, AuditLog, ConnectorIdempotencyKey
from ..schemas import (
    AccountingConnectorRead,
    AccountingConnectorUpdate,
    AccountingDryRunRequest,
    AccountingDryRunResponse,
)
from ..tenancy import TenantContext, require_roles

router = APIRouter(prefix="/api/v1/accounting", tags=["accounting"])
SUPPORTED_PROVIDERS: frozenset[str] = frozenset({"sage"})


def _connector_read(connector: AccountingConnector) -> dict:
    return {
        "id": connector.id,
        "organization_id": connector.organization_id,
        "provider": connector.provider,
        "status": connector.status,
        "configuration": json.loads(connector.configuration or "{}"),
        "last_sync_at": connector.last_sync_at,
        "created_at": connector.created_at,
        "updated_at": connector.updated_at,
    }


@router.get("/oauth/status")
def oauth_status(
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
):
    del context
    configured = all((
        settings.sage_client_id,
        settings.sage_client_secret,
        settings.sage_redirect_uri,
        settings.sage_authorization_url,
        settings.sage_token_url,
    ))
    return {
        "provider": "sage",
        "configured": configured,
        "enabled": configured and settings.sage_sync_enabled,
        "scopes": [scope for scope in settings.sage_scopes.split() if scope],
        "callback_configured": bool(settings.sage_redirect_uri),
        "message": (
            "OAuth Sage prêt à être activé."
            if configured
            else "Renseignez les URLs OAuth, le client, le secret et le callback Sage."
        ),
    }


@router.get("/oauth/start")
def oauth_start(
    context: TenantContext = Depends(require_roles("administrateur")),
):
    if not all((
        settings.sage_client_id,
        settings.sage_client_secret,
        settings.sage_redirect_uri,
        settings.sage_authorization_url,
        settings.sage_token_url,
    )):
        raise HTTPException(503, "La configuration OAuth Sage est incomplète.")
    timestamp = str(int(time.time()))
    nonce = secrets.token_urlsafe(16)
    state_payload = f"{context.organization_id}:{timestamp}:{nonce}"
    signature = hmac.new(
        settings.sage_client_secret.encode(),
        state_payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    state = f"{state_payload}:{signature}"
    query = urlencode({
        "response_type": "code",
        "client_id": settings.sage_client_id,
        "redirect_uri": settings.sage_redirect_uri,
        "scope": settings.sage_scopes,
        "state": state,
    })
    return {"provider": "sage", "authorization_url": f"{settings.sage_authorization_url}?{query}"}


@router.get("/connector", response_model=AccountingConnectorRead)
def get_connector(
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    connector = db.query(AccountingConnector).filter_by(organization_id=context.organization_id).first()
    if not connector:
        raise HTTPException(404, "Aucun connecteur comptable n'est configuré.")
    return _connector_read(connector)


@router.put("/connector", response_model=AccountingConnectorRead)
def configure_connector(
    payload: AccountingConnectorUpdate,
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    if payload.provider.lower() == "sage" and not settings.sage_client_id:
        raise HTTPException(503, "Le connecteur Sage est sélectionné mais ses identifiants OAuth ne sont pas configurés.")
    connector = db.query(AccountingConnector).filter_by(organization_id=context.organization_id).first()
    if connector:
        connector.provider = payload.provider
        connector.status = payload.status
        connector.configuration = json.dumps(payload.configuration, ensure_ascii=False, sort_keys=True)
    else:
        connector = AccountingConnector(
            organization_id=context.organization_id,
            provider=payload.provider,
            status=payload.status,
            configuration=json.dumps(payload.configuration, ensure_ascii=False, sort_keys=True),
        )
        db.add(connector)
        db.flush()
    record_audit(db, context, "accounting.connector.configured", "accounting_connector", connector.id,
                 {"provider": payload.provider, "status": payload.status})
    db.commit()
    db.refresh(connector)
    return _connector_read(connector)


@router.post("/sync/dry-run", response_model=AccountingDryRunResponse)
def dry_run_sync(
    payload: AccountingDryRunRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=128),
    legacy_idempotency_key: str | None = Header(default=None, alias="X-Idempotency-Key", min_length=1, max_length=128),
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    idempotency_key = idempotency_key or legacy_idempotency_key
    if not idempotency_key:
        raise HTTPException(400, "L'en-tête Idempotency-Key est obligatoire.")
    connector = db.query(AccountingConnector).filter_by(organization_id=context.organization_id).first()
    provider = (payload.provider or (connector.provider if connector else "")).lower()
    canonical = json.dumps({"provider": provider, "since": payload.since.isoformat() if payload.since else None,
                            "until": payload.until.isoformat() if payload.until else None}, sort_keys=True)
    request_hash = hashlib.sha256(canonical.encode()).hexdigest()
    previous = db.query(ConnectorIdempotencyKey).filter_by(
        organization_id=context.organization_id, key=idempotency_key,
    ).first()
    if previous:
        if previous.request_hash != request_hash:
            raise HTTPException(409, "La clé d'idempotence a déjà été utilisée avec une autre requête.")
        return JSONResponse(status_code=previous.status_code, content=json.loads(previous.response))

    if not provider or provider not in SUPPORTED_PROVIDERS:
        response = {
            "code": "unsupported_provider",
            "message": f"Le fournisseur comptable '{provider or 'non défini'}' n'est pas pris en charge.",
            "provider": provider,
            "dry_run": True,
        }
        record_audit(db, context, "accounting.sync.dry_run", "accounting_connector",
                     connector.id if connector else None, {"provider": provider, "result": "unsupported", "idempotency_key": idempotency_key})
        db.add(ConnectorIdempotencyKey(
            organization_id=context.organization_id, key=idempotency_key, request_hash=request_hash,
            status_code=422, response=json.dumps(response, ensure_ascii=False),
        ))
        db.commit()
        return JSONResponse(status_code=422, content=response)

    response = {"code": "dry_run_ready", "message": "Aucune écriture n'a été envoyée.", "provider": provider, "dry_run": True}
    record_audit(db, context, "accounting.sync.dry_run", "accounting_connector",
                 connector.id if connector else None, {"provider": provider, "result": "ready", "idempotency_key": idempotency_key})
    db.add(ConnectorIdempotencyKey(
        organization_id=context.organization_id, key=idempotency_key, request_hash=request_hash,
        status_code=200, response=json.dumps(response, ensure_ascii=False),
    ))
    db.commit()
    return response


@router.get("/sync/history", response_model=list[dict[str, object]])
def sync_history(
    limit: int = 50,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    rows = db.query(AuditLog).filter(
        AuditLog.organization_id == context.organization_id,
        AuditLog.action == "accounting.sync.dry_run",
    ).order_by(AuditLog.created_at.desc()).limit(min(max(limit, 1), 200)).all()
    return [
        {
            "id": item.id,
            "provider": json.loads(item.details or "{}").get("provider", ""),
            "result": json.loads(item.details or "{}").get("result", ""),
            "idempotency_key": json.loads(item.details or "{}").get("idempotency_key"),
            "created_at": item.created_at,
            "actor_user_id": item.user_id,
        }
        for item in rows
    ]
