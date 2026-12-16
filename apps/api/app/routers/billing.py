import hashlib
import hmac
import json
import time
from datetime import datetime, timezone
import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Organization, StripeWebhookEvent, Subscription
from ..audit import record_audit
from ..entitlements import PLAN_LIMITS, current_plan
from ..tenancy import TenantContext, get_tenant_context, require_roles

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])
OFFER_CATALOG = [
    {"key": "public-essential", "brand": "PUBLIC", "name": "IMMO-PILOT PUBLIC — Essential", "amount": 480000, "currency": "eur", "interval": "year", "custom": False, "features": ["Inventaire des bâtiments", "Dépenses et contrats", "Alertes d’échéance"]},
    {"key": "public-standard", "brand": "PUBLIC", "name": "IMMO-PILOT PUBLIC — Standard", "amount": 1200000, "currency": "eur", "interval": "year", "custom": False, "features": ["Tout Essential", "Performance énergétique", "Rapports exécutifs", "Exports CSV, XLSX et PDF"]},
    {"key": "public-advanced", "brand": "PUBLIC", "name": "IMMO-PILOT PUBLIC — Advanced", "amount": 2400000, "currency": "eur", "interval": "year", "custom": False, "features": ["Tout Standard", "Comparaison multisites", "Benchmarks anonymisés", "Recommandations d’optimisation"]},
    {"key": "public-enterprise", "brand": "PUBLIC", "name": "IMMO-PILOT PUBLIC — Enterprise", "amount": 4800000, "currency": "eur", "interval": "year", "custom": False, "features": ["Tout Advanced", "RBAC et audit complet", "Exports comptables préparatoires", "Accompagnement prioritaire"]},
    {"key": "public-group", "brand": "PUBLIC", "name": "IMMO-PILOT PUBLIC — Group", "amount": None, "currency": "eur", "interval": "year", "custom": True, "features": ["Parc immobilier illimité", "Déploiement multi-entités", "SLA et accompagnement dédié", "Tarification sur mesure"]},
    {"key": "business-starter", "brand": "BUSINESS", "name": "IMMO-PILOT BUSINESS — Starter", "amount": 2900, "currency": "eur", "interval": "month", "custom": False, "features": ["Portefeuille immobilier", "Dépenses et contrats", "Indicateurs de coûts", "Alertes opérationnelles"]},
    {"key": "business-pro", "brand": "BUSINESS", "name": "IMMO-PILOT BUSINESS — Pro", "amount": 9900, "currency": "eur", "interval": "month", "custom": False, "features": ["Tout Starter", "Gestion multisite", "Maintenance", "Prévisions et scénarios"]},
    {"key": "business-advanced", "brand": "BUSINESS", "name": "IMMO-PILOT BUSINESS — Advanced", "amount": 24900, "currency": "eur", "interval": "month", "custom": False, "features": ["Tout Pro", "Benchmarks anonymisés", "Comparateurs énergie et assurance", "Exports comptables préparatoires"]},
    {"key": "business-enterprise", "brand": "BUSINESS", "name": "IMMO-PILOT BUSINESS — Enterprise", "amount": None, "currency": "eur", "interval": "month", "custom": True, "features": ["Tout Advanced", "Portefeuille multi-entités", "SLA et sécurité renforcée", "Accompagnement dédié"]},
    {"key": "agency-starter", "brand": "AGENCY", "name": "IMMO-PILOT AGENCY — Starter", "amount": 4900, "currency": "eur", "interval": "month", "custom": False, "features": ["CRM contacts et prospects", "Biens et portefeuille agence", "Pipeline d’opportunités", "Suivi des mandats"]},
    {"key": "agency-pro", "brand": "AGENCY", "name": "IMMO-PILOT AGENCY — Pro", "amount": 14900, "currency": "eur", "interval": "month", "custom": False, "features": ["Tout Starter", "Transactions et étapes commerciales", "Mandats exclusifs et simples", "Rapports et exports", "Rôles et journal d’audit"]},
    {"key": "agency-enterprise", "brand": "AGENCY", "name": "IMMO-PILOT AGENCY — Enterprise", "amount": None, "currency": "eur", "interval": "month", "custom": True, "features": ["Tout Pro", "Agences et équipes multi-sites", "Portail propriétaires", "Workflows CRM et signature interopérables", "Accompagnement dédié"]},
    {"key": "home-free", "brand": "HOME", "name": "IMMO-PILOT HOME — Free", "amount": 0, "currency": "eur", "interval": "month", "custom": False, "features": ["Un bien immobilier", "Suivi des dépenses", "Budget mensuel"]},
    {"key": "home-plus", "brand": "HOME", "name": "IMMO-PILOT HOME — Plus", "amount": 490, "currency": "eur", "interval": "month", "custom": False, "features": ["Tout Free", "Crédits immobiliers", "Contrats et alertes", "Comparateurs"]},
    {"key": "home-premium", "brand": "HOME", "name": "IMMO-PILOT HOME — Premium", "amount": 990, "currency": "eur", "interval": "month", "custom": False, "features": ["Tout Plus", "Gestion locative et registre des paiements", "Analyse énergétique", "Scénarios de décision"]},
    {"key": "home-investor", "brand": "HOME", "name": "IMMO-PILOT HOME — Investor", "amount": 1990, "currency": "eur", "interval": "month", "custom": False, "features": ["Tout Premium", "Portefeuille multi-biens", "Rentabilité et financement", "Exports avancés"]},
]

OFFER_READINESS = {
    "public-enterprise": {
        "status": "partial",
        "limitations": ["Les connecteurs comptables de production ne sont pas encore synchronisés en temps réel."],
    },
    "business-advanced": {
        "status": "partial",
        "limitations": ["Les exports comptables sont disponibles, mais les synchronisations ERP restent à connecter."],
    },
    "agency-enterprise": {
        "status": "partial",
        "limitations": ["Les portails sont disponibles côté API ; les adaptateurs CRM, e-signature qualifiée et portails externes restent à connecter."],
    },
    "home-premium": {
        "status": "partial",
        "limitations": ["La fiscalité produite est indicative ; IRL, génération récurrente et télétransmission restent à industrialiser."],
    },
}


def _configured_prices() -> dict[str, str]:
    prices: dict[str, str] = {}
    for entry in settings.stripe_price_ids.split(","):
        if "=" in entry:
            plan, price_id = entry.split("=", 1)
            if plan.strip() and price_id.strip():
                prices[plan.strip()] = price_id.strip()
    return prices


def _stripe_request(path: str, data: dict[str, str]) -> dict:
    if not settings.stripe_secret_key:
        raise HTTPException(503, "La facturation Stripe n'est pas configurée.")
    response = httpx.post(
        f"https://api.stripe.com/v1/{path}",
        headers={"Authorization": f"Bearer {settings.stripe_secret_key}"},
        data=data,
        timeout=15,
    )
    if response.status_code >= 300:
        raise HTTPException(502, "Stripe a refusé la demande.")
    return response.json()


@router.get("/plans", response_model=list[dict[str, object]])
def list_plans(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    organization = db.get(Organization, context.organization_id)
    brand = organization.brand if organization else ""
    configured = _configured_prices()
    return [
        {
            **offer,
            "plan": offer["key"],
            **OFFER_READINESS.get(offer["key"], {"status": "operational", "limitations": []}),
            "price_id": configured.get(offer["key"], ""),
            "display_price": "Sur devis" if offer["custom"] else (
                "0 €" if offer["amount"] == 0 else
                f"{offer['amount'] / 100:.2f} € / {'an' if offer['interval'] == 'year' else 'mois'}"
            ),
            "recommended": offer["brand"] == brand,
        }
        for offer in OFFER_CATALOG
    ]


@router.get("/entitlements", response_model=dict[str, object])
def entitlements(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    organization = db.get(Organization, context.organization_id)
    subscription = db.query(Subscription).filter(
        Subscription.organization_id == context.organization_id,
    ).first()
    plan = current_plan(db, context.organization_id)
    offer = next((item for item in OFFER_CATALOG if item["key"] == plan), None)
    if not offer or offer["brand"] != organization.brand:
        plan = "free"
        offer = None
    return {
        "brand": organization.brand,
        "plan": plan,
        "features": offer["features"] if offer else [],
        "limits": PLAN_LIMITS.get(plan, PLAN_LIMITS["free"]),
        "status": subscription.status if subscription else "trialing",
        "readiness": OFFER_READINESS.get(plan, {"status": "operational", "limitations": []}),
    }


@router.post("/checkout", response_model=dict)
def create_checkout(
    price_id: str,
    success_url: str,
    cancel_url: str,
    context: TenantContext = Depends(require_roles("administrateur")),
    db: Session = Depends(get_db),
):
    configured_prices = _configured_prices()
    if not configured_prices:
        raise HTTPException(503, "Aucun prix Stripe n'est configuré.")
    organization = db.get(Organization, context.organization_id)
    allowed_price_ids = {
        configured_prices[offer["key"]]
        for offer in OFFER_CATALOG
        if offer["brand"] == organization.brand and offer["key"] in configured_prices
    }
    if price_id not in allowed_price_ids:
        raise HTTPException(400, "Prix Stripe non autorisé.")
    subscription = db.query(Subscription).filter(Subscription.organization_id == context.organization_id).first()
    if not subscription:
        organization = db.get(Organization, context.organization_id)
        subscription = Subscription(organization_id=context.organization_id, product=organization.brand, plan="free")
        db.add(subscription)
        db.commit()
        db.refresh(subscription)
    session = _stripe_request("checkout/sessions", {
        "mode": "subscription",
        "line_items[0][price]": price_id,
        "line_items[0][quantity]": "1",
        "success_url": success_url,
        "cancel_url": cancel_url,
        "client_reference_id": str(context.organization_id),
        "metadata[organization_id]": str(context.organization_id),
    })
    record_audit(db, context, "checkout", "subscription", subscription.id, details={"price_id": price_id})
    db.commit()
    return {"id": session.get("id"), "url": session.get("url")}


@router.post("/webhook", status_code=204)
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
):
    if not settings.stripe_webhook_secret:
        raise HTTPException(503, "Le webhook Stripe n'est pas configuré.")
    payload = await request.body()
    if not stripe_signature or not _verify_signature(payload, stripe_signature, settings.stripe_webhook_secret):
        raise HTTPException(400, "Signature Stripe invalide.")
    try:
        event = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise HTTPException(400, "Événement Stripe invalide.") from exc
    event_id = event.get("id")
    event_type = event.get("type")
    if not isinstance(event_id, str) or not event_id or not isinstance(event_type, str) or not event_type:
        raise HTTPException(400, "Événement Stripe incomplet.")
    db.add(StripeWebhookEvent(event_id=event_id, event_type=event_type))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return
    obj = event.get("data", {}).get("object", {})
    metadata = obj.get("metadata") or {}
    organization_id = metadata.get("organization_id") or obj.get("client_reference_id")
    if organization_id:
        try:
            organization_id = int(organization_id)
        except (TypeError, ValueError) as exc:
            db.rollback()
            raise HTTPException(400, "Organisation Stripe invalide.") from exc
    if organization_id and event_type in {
        "checkout.session.completed", "invoice.paid", "customer.subscription.updated",
    }:
        subscription = db.query(Subscription).filter(
            Subscription.organization_id == organization_id
        ).first()
        if subscription:
            subscription.status = "active"
            subscription.provider_customer_id = obj.get("customer") or subscription.provider_customer_id
            price_id = (obj.get("items", {}).get("data", [{}])[0].get("price", {}).get("id"))
            plan = next((name for name, value in _configured_prices().items() if value == price_id), None)
            if plan:
                subscription.plan = plan
            period_end = obj.get("current_period_end")
            if period_end:
                subscription.current_period_end = datetime.fromtimestamp(period_end, tz=timezone.utc).date()
    elif organization_id and event_type in {"invoice.payment_failed", "customer.subscription.deleted"}:
        subscription = db.query(Subscription).filter(
            Subscription.organization_id == organization_id
        ).first()
        if subscription:
            subscription.status = "past_due" if event_type == "invoice.payment_failed" else "canceled"
    db.commit()


def _verify_signature(payload: bytes, header: str, secret: str) -> bool:
    values = dict(part.split("=", 1) for part in header.split(",") if "=" in part)
    timestamp = values.get("t")
    signature = values.get("v1")
    try:
        timestamp_value = int(timestamp or "")
    except ValueError:
        return False
    if not timestamp or not signature or abs(time.time() - timestamp_value) > 300:
        return False
    signed = f"{timestamp}.".encode() + payload
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
