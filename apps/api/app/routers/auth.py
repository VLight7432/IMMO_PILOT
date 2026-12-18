from datetime import datetime, timedelta
import base64
import secrets

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..auth import create_token, get_current_user, hash_password, revoke_user_tokens, verify_password, verify_totp
from ..database import get_db
from ..models import AuditLog, Membership, Organization, PasswordResetToken, User, MfaFactor
from ..schemas import (
    LoginRequest, PasswordResetConfirm, PasswordResetRequest, PasswordResetResponse,
    RegisterRequest, TokenRead, UserRead, MfaSetupRead, MfaStatusRead, MfaDisableRequest,
)
from ..config import settings
from ..rate_limit import enforce_rate_limit
from ..time_utils import utc_naive, utcnow

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


@router.post("/register", response_model=TokenRead, status_code=201)
def register(request: Request, payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    enforce_rate_limit(request, "auth-register", 5, subject=email)
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "Cette adresse électronique est déjà utilisée.")
    brand = payload.brand.upper()
    if brand not in {"PUBLIC", "BUSINESS", "HOME", "AGENCY"}:
        raise HTTPException(400, "Marque inconnue.")
    user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password))
    db.add(user)
    db.flush()
    organization_name = payload.organization_name.strip() or f"Espace de {payload.full_name.strip() or email}"
    organization = Organization(name=organization_name, brand=brand)
    db.add(organization)
    db.flush()
    db.add(Membership(user_id=user.id, organization_id=organization.id, role="administrateur"))
    token = create_token(db, user)
    return TokenRead(access_token=token, user=user)


@router.post("/login", response_model=TokenRead)
def login(request: Request, payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    enforce_rate_limit(request, "auth-login", 10, subject=email)
    user = db.query(User).filter(User.email == email).first()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Identifiants invalides.")
    factor = db.query(MfaFactor).filter(MfaFactor.user_id == user.id, MfaFactor.enabled.is_(True)).first()
    if factor and (not payload.mfa_code or not verify_totp(factor.secret, payload.mfa_code)):
        raise HTTPException(401, "Code MFA requis ou invalide.")
    return TokenRead(access_token=create_token(db, user), user=user)


@router.post("/session", response_model=TokenRead)
def create_external_session(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Exchange a validated external identity token for a local API session."""
    return TokenRead(access_token=create_token(db, user), user=user)


@router.post("/logout", status_code=204)
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    revoke_user_tokens(db, user)
    db.commit()


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)):
    return user


@router.get("/me/export")
def export_personal_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    memberships = db.query(Membership, Organization).join(
        Organization, Organization.id == Membership.organization_id
    ).filter(Membership.user_id == user.id).all()
    audits = db.query(AuditLog).filter(AuditLog.user_id == user.id).order_by(AuditLog.created_at.desc()).all()
    return JSONResponse({
        "profile": {
            "email": user.email,
            "full_name": user.full_name,
            "is_active": user.is_active,
            "created_at": user.created_at.isoformat(),
        },
        "memberships": [
            {
                "organization_id": membership.organization_id,
                "organization_name": organization.name,
                "role": membership.role,
                "site_id": membership.site_id,
                "is_active": membership.is_active,
            }
            for membership, organization in memberships
        ],
        "audit_events": [
            {
                "action": audit.action,
                "resource_type": audit.resource_type,
                "resource_id": audit.resource_id,
                "details": audit.details,
                "created_at": audit.created_at.isoformat(),
            }
            for audit in audits
        ],
    })


@router.delete("/me", status_code=204)
def erase_personal_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(PasswordResetToken).filter(PasswordResetToken.user_id == user.id).delete(synchronize_session=False)
    db.query(MfaFactor).filter(MfaFactor.user_id == user.id).delete(synchronize_session=False)
    db.query(Membership).filter(Membership.user_id == user.id).delete(synchronize_session=False)
    revoke_user_tokens(db, user)
    user.email = f"deleted-user-{user.id}@invalid.local"
    user.full_name = "Utilisateur supprimé"
    user.password_hash = hash_password(secrets.token_urlsafe(32))
    user.is_active = False
    db.commit()


@router.get("/mfa", response_model=MfaStatusRead)
def mfa_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    factor = db.query(MfaFactor).filter(MfaFactor.user_id == user.id).first()
    return MfaStatusRead(enabled=bool(factor and factor.enabled))


@router.post("/mfa/setup", response_model=MfaSetupRead)
def mfa_setup(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    factor = db.query(MfaFactor).filter(MfaFactor.user_id == user.id).first()
    if factor and factor.enabled:
        raise HTTPException(409, "Le MFA est déjà activé pour ce compte.")
    if not factor:
        factor = MfaFactor(user_id=user.id, secret=base64.b32encode(secrets.token_bytes(20)).decode().rstrip("="))
        db.add(factor)
    db.commit()
    db.refresh(factor)
    uri = f"otpauth://totp/IMMO-PILOT:{user.email}?secret={factor.secret}&issuer=IMMO-PILOT"
    return MfaSetupRead(secret=factor.secret, otpauth_uri=uri)


@router.post("/mfa/enable", response_model=MfaStatusRead)
def mfa_enable(code: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    factor = db.query(MfaFactor).filter(MfaFactor.user_id == user.id).first()
    if not factor or not verify_totp(factor.secret, code):
        raise HTTPException(400, "Code MFA invalide.")
    factor.enabled = True
    db.commit()
    return MfaStatusRead(enabled=True)


@router.delete("/mfa", response_model=MfaStatusRead)
def mfa_disable(
    payload: MfaDisableRequest | None = Body(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    factor = db.query(MfaFactor).filter(MfaFactor.user_id == user.id).first()
    if not factor or not factor.enabled:
        return MfaStatusRead(enabled=False)
    if payload is None:
        raise HTTPException(400, "Une réauthentification est requise.")
    if not payload.password and not payload.code:
        raise HTTPException(400, "Une réauthentification est requise.")
    if payload.password and not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Réauthentification invalide.")
    if payload.code and (not factor or not verify_totp(factor.secret, payload.code)):
        raise HTTPException(401, "Code MFA invalide.")
    factor.enabled = False
    db.commit()
    return MfaStatusRead(enabled=False)


@router.post("/password-reset/request", response_model=PasswordResetResponse, status_code=202)
def request_password_reset(request: Request, payload: PasswordResetRequest, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "auth-password-reset", 5, subject=payload.email)
    if settings.app_env.lower() in {"production", "prod"} and (
        settings.messaging_provider.lower() == "none" or not settings.messaging_api_url
    ):
        raise HTTPException(503, "Le service d'envoi des e-mails de récupération n'est pas configuré.")
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    token = None
    if user and user.is_active:
        token = secrets.token_urlsafe(48)
        db.add(PasswordResetToken(
            token=token,
            user_id=user.id,
            expires_at=utcnow() + timedelta(hours=1),
        ))
        db.commit()
    response = PasswordResetResponse(message="Si le compte existe, un lien de récupération sera envoyé.")
    if settings.expose_reset_tokens and settings.app_env == "development":
        response.reset_token = token
    return response


@router.post("/password-reset/confirm", response_model=TokenRead)
def confirm_password_reset(payload: PasswordResetConfirm, db: Session = Depends(get_db)):
    reset = db.get(PasswordResetToken, payload.token)
    if not reset or reset.used_at or utc_naive(reset.expires_at) <= utcnow() or not reset.user.is_active:
        raise HTTPException(400, "Lien de récupération invalide ou expiré.")
    reset.user.password_hash = hash_password(payload.password)
    reset.used_at = utcnow()
    revoke_user_tokens(db, reset.user)
    token = create_token(db, reset.user)
    return TokenRead(access_token=token, user=reset.user)
