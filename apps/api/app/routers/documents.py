from pathlib import Path
from uuid import uuid4
import logging
import shlex
import subprocess
import tempfile

from datetime import date, timedelta, datetime
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
import httpx
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Document, Property, Contract
from ..audit import record_audit
from ..entitlements import enforce_storage_limit
from ..schemas import DocumentRead
from ..tenancy import TenantContext, get_tenant_context, require_roles, site_scope
from ..time_utils import utcnow

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])
logger = logging.getLogger(__name__)
ALLOWED_TYPES = {"application/pdf", "image/png", "image/jpeg", "text/plain"}


def _scan_document(content: bytes, filename: str) -> None:
    if not settings.antivirus_command:
        if settings.app_env.lower() in {"production", "prod"}:
            raise HTTPException(503, "Le contrôle antivirus est obligatoire en production.")
        return
    command = shlex.split(settings.antivirus_command)
    if not command:
        raise HTTPException(503, "Configuration antivirus invalide.")
    with tempfile.NamedTemporaryFile(prefix="immopilot-scan-", suffix=Path(filename).suffix) as temporary:
        temporary.write(content)
        temporary.flush()
        try:
            result = subprocess.run(
                [*command, temporary.name],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise HTTPException(503, "Service antivirus indisponible.") from error
    if result.returncode == 1:
        raise HTTPException(422, "Document rejeté par l’antivirus.")
    if result.returncode != 0:
        raise HTTPException(503, "Le contrôle antivirus a échoué.")


def _validate_content(content: bytes, content_type: str) -> None:
    signatures = {
        "application/pdf": b"%PDF-",
        "image/png": b"\x89PNG\r\n\x1a\n",
        "image/jpeg": b"\xff\xd8\xff",
    }
    signature = signatures.get(content_type)
    if signature and not content.startswith(signature):
        raise HTTPException(415, "Le contenu ne correspond pas au type déclaré.")
    if content_type == "text/plain" and b"\x00" in content:
        raise HTTPException(415, "Le document texte contient des données binaires.")


def _storage_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.supabase_service_role_key}", "apikey": settings.supabase_service_role_key}


def _remote_path(organization_id: int, filename: str) -> str:
    return f"{organization_id}/{uuid4().hex}-{Path(filename).name}"


def _attempt_storage_delete(document: Document) -> tuple[bool, str | None]:
    try:
        if (
            settings.supabase_url
            and settings.supabase_service_role_key
            and settings.document_storage_provider.lower() != "local"
            and not Path(document.storage_path).is_file()
        ):
            response = httpx.delete(
                f"{settings.supabase_url.rstrip('/')}/storage/v1/object/{settings.supabase_storage_bucket}",
                headers={**_storage_headers(), "Content-Type": "application/json"},
                json={"prefixes": [document.storage_path]},
                timeout=10,
            )
            if response.status_code >= 300:
                return False, f"storage_http_{response.status_code}"
        else:
            Path(document.storage_path).unlink(missing_ok=True)
    except (OSError, httpx.HTTPError) as error:
        return False, type(error).__name__
    return True, None


def _record_storage_attempt(document: Document, success: bool, error: str | None) -> None:
    document.storage_delete_attempts += 1
    document.storage_delete_status = "completed" if success else "failed"
    document.storage_delete_error = error
    document.storage_deleted_at = utcnow() if success else None


@router.get("", response_model=list[DocumentRead])
def list_documents(
    property_id: int | None = Query(default=None),
    contract_id: int | None = Query(default=None),
    content_type: str | None = Query(default=None),
    include_expired: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    query = db.query(Document).filter(
        Document.organization_id == context.organization_id,
        Document.deleted_at.is_(None),
    )
    if property_id is not None:
        query = query.filter(Document.property_id == property_id)
    if contract_id is not None:
        query = query.filter(Document.contract_id == contract_id)
    if content_type:
        query = query.filter(Document.content_type == content_type)
    if not include_expired:
        query = query.filter(
            (Document.retention_until.is_(None)) | (Document.retention_until >= date.today())
        )
    if context.site_id is not None:
        query = query.join(Property).filter(site_scope(context, Property.site_id))
    return query.order_by(Document.created_at.desc()).offset(offset).limit(limit).all()


@router.post("", response_model=DocumentRead, status_code=201)
def upload_document(
    file: UploadFile = File(...),
    property_id: int | None = None,
    contract_id: int | None = None,
    retention_days: int | None = Query(default=None, ge=1, le=3650),
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(415, "Type de document non autorisé.")
    if property_id and not db.query(Property).filter(
        Property.id == property_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first():
        raise HTTPException(404, "Bien introuvable.")
    contract = None
    if contract_id:
        contract = db.query(Contract).join(Property, Property.id == Contract.property_id).filter(
            Contract.id == contract_id,
            Contract.organization_id == context.organization_id,
            Property.organization_id == context.organization_id,
            site_scope(context, Property.site_id),
        ).first()
        if not contract:
            raise HTTPException(404, "Contrat introuvable.")
    content = file.file.read(settings.max_document_size_bytes + 1)
    if len(content) > settings.max_document_size_bytes:
        raise HTTPException(413, "Document trop volumineux.")
    if not content:
        raise HTTPException(422, "Le document est vide.")
    enforce_storage_limit(db, context.organization_id, len(content))
    original_name = Path(file.filename or "document").name
    if not original_name.strip() or original_name in {".", ".."}:
        raise HTTPException(422, "Nom de document invalide.")
    if property_id and contract and contract.property_id != property_id:
        raise HTTPException(422, "Le contrat n'est pas rattaché au bien sélectionné.")
    _validate_content(content, file.content_type or "")
    _scan_document(content, original_name)
    remote_storage_configured = bool(settings.supabase_url and settings.supabase_service_role_key)
    if settings.document_storage_provider.lower() == "supabase" and not remote_storage_configured:
        raise HTTPException(503, "Supabase Storage est requis mais n'est pas configuré.")
    if settings.app_env.lower() in {"production", "prod"} and (
        settings.document_storage_provider.lower() != "supabase" or not remote_storage_configured
    ):
        raise HTTPException(503, "Supabase Storage privé est obligatoire en production.")
    storage_path = Path(settings.document_storage_path) / str(context.organization_id) / f"{uuid4().hex}-{original_name}"
    if remote_storage_configured and settings.document_storage_provider.lower() != "local":
        storage_path_value = _remote_path(context.organization_id, original_name)
        response = httpx.post(
            f"{settings.supabase_url.rstrip('/')}/storage/v1/object/{settings.supabase_storage_bucket}/{storage_path_value}",
            headers={**_storage_headers(), "Content-Type": file.content_type or "application/octet-stream"},
            content=content,
            timeout=30,
        )
        if response.status_code >= 300:
            raise HTTPException(502, "Échec du stockage documentaire.")
    else:
        storage_path.parent.mkdir(parents=True, exist_ok=True)
        storage_path.write_bytes(content)
        storage_path_value = str(storage_path)
    document = Document(
        organization_id=context.organization_id,
        property_id=property_id,
        contract_id=contract_id,
        filename=original_name,
        content_type=file.content_type or "application/octet-stream",
        storage_path=storage_path_value,
        size_bytes=len(content),
        uploaded_by=context.user.id,
        retention_until=date.today() + timedelta(days=retention_days) if retention_days else None,
    )
    db.add(document)
    record_audit(db, context, "upload", "document", details={"filename": original_name})
    db.commit()
    db.refresh(document)
    return document


@router.post("/purge-expired", status_code=204)
def purge_expired_documents(
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    expired = db.query(Document).filter(
        Document.organization_id == context.organization_id,
        Document.retention_until.is_not(None),
        Document.retention_until < date.today(),
        Document.deleted_at.is_(None),
    ).all()
    for document in expired:
        document.deleted_at = utcnow()
        document.storage_delete_status = "pending"
        record_audit(db, context, "purge", "document", document.id)
    db.commit()
    for document in expired:
        success, error = _attempt_storage_delete(document)
        _record_storage_attempt(document, success, error)
        if not success:
            logger.warning("Document storage cleanup pending: document_id=%s error=%s", document.id, error)
    db.commit()


@router.post("/storage-cleanup")
def retry_storage_cleanup(
    limit: int = Query(default=100, ge=1, le=500),
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    documents = db.query(Document).filter(
        Document.organization_id == context.organization_id,
        Document.deleted_at.is_not(None),
        Document.storage_delete_status != "completed",
    ).order_by(Document.deleted_at.asc()).limit(limit).all()
    completed = 0
    failed = 0
    for document in documents:
        success, error = _attempt_storage_delete(document)
        _record_storage_attempt(document, success, error)
        if success:
            completed += 1
        else:
            failed += 1
            logger.warning("Document storage cleanup retry failed: document_id=%s error=%s", document.id, error)
    db.commit()
    return {"processed": len(documents), "completed": completed, "failed": failed}


@router.get("/{document_id}/download")
def download_document(
    document_id: int,
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    query = db.query(Document).filter(
        Document.id == document_id, Document.organization_id == context.organization_id,
        Document.deleted_at.is_(None),
    )
    if context.site_id is not None:
        query = query.join(Property).filter(site_scope(context, Property.site_id))
    document = query.first()
    if not document:
        raise HTTPException(404, "Document introuvable.")
    if settings.supabase_url and settings.supabase_service_role_key and settings.document_storage_provider.lower() != "local" and not Path(document.storage_path).is_file():
        response = httpx.post(
            f"{settings.supabase_url.rstrip('/')}/storage/v1/object/sign/{settings.supabase_storage_bucket}/{document.storage_path}",
            headers=_storage_headers(), json={"expiresIn": 300}, timeout=10,
        )
        if response.status_code >= 300:
            raise HTTPException(502, "Impossible de générer le lien documentaire.")
        signed = response.json().get("signedURL")
        if not signed:
            raise HTTPException(502, "Réponse de stockage invalide.")
        return {"url": f"{settings.supabase_url.rstrip('/')}/storage/v1{signed}"}
    if not Path(document.storage_path).is_file():
        raise HTTPException(404, "Document introuvable.")
    return FileResponse(document.storage_path, media_type=document.content_type, filename=document.filename)


@router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: int,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    query = db.query(Document).filter(
        Document.id == document_id, Document.organization_id == context.organization_id,
        Document.deleted_at.is_(None),
    )
    if context.site_id is not None:
        query = query.join(Property).filter(site_scope(context, Property.site_id))
    document = query.first()
    if not document:
        raise HTTPException(404, "Document introuvable.")
    document.deleted_at = utcnow()
    document.storage_delete_status = "pending"
    record_audit(db, context, "delete", "document", document.id)
    db.commit()
    success, error = _attempt_storage_delete(document)
    _record_storage_attempt(document, success, error)
    if not success:
        logger.warning("Document storage cleanup pending: document_id=%s error=%s", document.id, error)
    db.commit()
