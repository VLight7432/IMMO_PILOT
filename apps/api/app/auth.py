import hashlib
import hmac
import secrets
import base64
import struct
import time
import logging
from datetime import datetime, timedelta
import httpx
from threading import Lock

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import update
from sqlalchemy.orm import Session

from .database import get_db
from .models import AccessToken, Membership, Organization, User, MfaFactor
from .config import settings
from .time_utils import utc_naive, utcnow

logger = logging.getLogger(__name__)
security = HTTPBearer(auto_error=False)
_REMOTE_USER_CACHE: dict[str, tuple[float, int]] = {}
_REMOTE_USER_CACHE_LOCK = Lock()
_REMOTE_USER_LOOKUP_LOCK = Lock()
_REMOTE_USER_CACHE_TTL_SECONDS = 30


def _remote_user_cache_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        salt_hex, digest_hex = encoded.split("$", 1)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 310_000)
        return hmac.compare_digest(digest.hex(), digest_hex)
    except ValueError:
        return False


def verify_totp(secret: str, code: str, at_time: int | None = None) -> bool:
    if not code.isdigit() or len(code) != 6:
        return False
    counter = int((at_time or int(time.time())) // 30)
    key = base64.b32decode(secret, casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 15
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7fffffff
    return hmac.compare_digest(f"{value % 1_000_000:06d}", code)


def create_token(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(48)
    db.add(AccessToken(
        token=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        user_id=user.id,
        expires_at=utcnow() + timedelta(seconds=settings.api_session_ttl_seconds),
    ))
    db.commit()
    return token


def _cached_remote_user(token: str, db: Session) -> User | None:
    cache_key = _remote_user_cache_key(token)
    with _REMOTE_USER_CACHE_LOCK:
        cached = _REMOTE_USER_CACHE.get(cache_key)
        if not cached or cached[0] <= time.time():
            _REMOTE_USER_CACHE.pop(cache_key, None)
            return None
        user = db.get(User, cached[1])
        if not user or not user.is_active:
            _REMOTE_USER_CACHE.pop(cache_key, None)
            return None
        return user


def _cache_remote_user(token: str, user: User) -> None:
    with _REMOTE_USER_CACHE_LOCK:
        _REMOTE_USER_CACHE[_remote_user_cache_key(token)] = (
            time.time() + _REMOTE_USER_CACHE_TTL_SECONDS,
            user.id,
        )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(401, "Authentification requise.", headers={"WWW-Authenticate": "Bearer"})
    token_hash = hashlib.sha256(credentials.credentials.encode("utf-8")).hexdigest()
    session = db.get(AccessToken, token_hash)
    legacy_session = False
    if session is None:
        # Compatibility with sessions issued before token-at-rest hashing.
        session = db.get(AccessToken, credentials.credentials)
        legacy_session = session is not None
    if session and not session.revoked_at and session.expires_at and utc_naive(session.expires_at) > utcnow() and session.user.is_active:
        user = session.user
        if legacy_session:
            db.execute(
                update(AccessToken)
                .where(AccessToken.token == credentials.credentials)
                .values(token=token_hash)
            )
            db.commit()
        return user
    cached_user = _cached_remote_user(credentials.credentials, db)
    if cached_user:
        return cached_user
    with _REMOTE_USER_LOOKUP_LOCK:
        cached_user = _cached_remote_user(credentials.credentials, db)
        if cached_user:
            return cached_user
        if settings.supabase_url and settings.supabase_publishable_key:
            try:
                response = httpx.get(
                    f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
                    headers={"apikey": settings.supabase_publishable_key, "Authorization": f"Bearer {credentials.credentials}"},
                    timeout=5,
                )
                response.raise_for_status()
                remote = response.json()
                email = (remote.get("email") or "").strip().lower()
                logger.info(
                    "Supabase identity response: has_email=%s has_subject=%s verified=%s",
                    bool(email),
                    bool(remote.get("id")),
                    bool(remote.get("email_confirmed_at") or remote.get("confirmed_at")),
                )
                if email and remote.get("id"):
                    user = _sync_external_user(
                        db,
                        remote,
                        email,
                        "supabase",
                        remote["id"],
                        verified=(
                            bool(remote.get("email_confirmed_at") or remote.get("confirmed_at"))
                        ),
                    )
                    if user:
                        _cache_remote_user(credentials.credentials, user)
                        return user
            except (httpx.HTTPError, ValueError) as error:
                logger.warning("Supabase identity lookup failed: %s", type(error).__name__)
        if settings.auth0_domain:
            try:
                response = httpx.get(
                    f"https://{settings.auth0_domain.rstrip('/')}/userinfo",
                    headers={"Authorization": f"Bearer {credentials.credentials}"},
                    timeout=5,
                )
                response.raise_for_status()
                remote = response.json()
                email = (remote.get("email") or "").strip().lower()
                logger.info(
                    "Auth0 identity response: has_email=%s has_subject=%s verified=%s",
                    bool(email),
                    bool(remote.get("sub")),
                    remote.get("email_verified"),
                )
                if email and remote.get("sub"):
                    user = _sync_external_user(
                        db,
                        remote,
                        email,
                        "auth0",
                        remote["sub"],
                        verified=remote.get("email_verified") is not False,
                    )
                    if user:
                        _cache_remote_user(credentials.credentials, user)
                        return user
                    if remote.get("email_verified") is False:
                        raise HTTPException(
                            403,
                            "Adresse e-mail Auth0 non vérifiée. Vérifiez votre boîte e-mail puis reconnectez-vous.",
                        )
            except (httpx.HTTPError, ValueError) as error:
                logger.warning("Auth0 identity lookup failed: %s", type(error).__name__)
    raise HTTPException(401, "Session invalide ou révoquée.", headers={"WWW-Authenticate": "Bearer"})


def _sync_external_user(
    db: Session,
    remote: dict,
    email: str,
    provider: str,
    subject: str,
    verified: bool,
) -> User | None:
    user = db.query(User).filter(
        User.external_provider == provider,
        User.external_subject == subject,
    ).first()
    if user and not user.is_active:
        return None
    if not user and not verified:
        return None
    if not user:
        user = db.query(User).filter(User.email == email).first()
    if user and (user.external_provider or user.external_subject):
        # A verified Supabase identity may take over an existing external
        # link during the provider migration; unverified collisions remain
        # rejected.
        if not (provider == "supabase" and verified):
            return None
    if not user:
        user = User(
            email=email,
            full_name=(remote.get("user_metadata") or {}).get("full_name")
            or remote.get("name")
            or remote.get("nickname")
            or email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
        )
        db.add(user)
        db.flush()
    user.external_provider = provider
    user.external_subject = subject
    db.commit()
    db.refresh(user)
    if not db.query(Membership).filter(Membership.user_id == user.id).first():
        metadata = remote.get("user_metadata") or {}
        requested_brand = str(metadata.get("brand") or "BUSINESS").upper()
        brand = requested_brand if requested_brand in {"HOME", "BUSINESS"} else "BUSINESS"
        organization = Organization(name=f"Espace de {user.full_name or user.email}", brand=brand)
        db.add(organization)
        db.flush()
        db.add(Membership(user_id=user.id, organization_id=organization.id, role="administrateur"))
        db.commit()
    return user if user.is_active else None


def revoke_user_tokens(db: Session, user: User) -> None:
    for token in user.tokens:
        if not token.revoked_at:
            token.revoked_at = utcnow()
