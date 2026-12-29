from collections.abc import Generator
import base64
import hashlib
import hmac
import io
import json
import struct
import time

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

from app.database import Base, get_db
from app.main import app
from app.auth import hash_password, verify_password
from app.config import settings
from app import rate_limit


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_db() -> Generator[Session, None, None]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health_exposes_request_id(client: TestClient):
    provided = "trace-request-123"
    response = client.get("/health", headers={"X-Request-ID": provided})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == provided

    generated = client.get("/health").headers["X-Request-ID"]
    assert generated
    assert len(generated) == 36


def test_qa_frontend_origin_is_allowed(client: TestClient):
    response = client.get(
        "/health",
        headers={"Origin": "https://immo-pilot-qa-web.vercel.app"},
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == (
        "https://immo-pilot-qa-web.vercel.app"
    )
    assert response.headers["Access-Control-Allow-Credentials"] == "true"


def test_readiness_checks_database(client: TestClient):
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_property_dossier_centralizes_related_records(client: TestClient):
    _, organization, headers = _account(client, "dossier@example.invalid")
    property_response = client.post("/api/v1/properties", headers=headers, json={
        "name": "Dossier central",
        "brand": "BUSINESS",
        "surface_m2": 120,
    })
    assert property_response.status_code == 201
    property_id = property_response.json()["id"]

    dossier = client.get(f"/api/v1/properties/{property_id}/dossier", headers=headers)

    assert dossier.status_code == 200
    payload = dossier.json()
    assert payload["property"]["id"] == property_id
    assert set(payload) == {"property", "completeness", "contracts", "documents", "expenses", "maintenance"}
    assert payload["contracts"] == []


def test_password_hash_is_not_reversible():
    encoded = hash_password("correct horse battery staple")
    assert encoded != "correct horse battery staple"
    assert verify_password("correct horse battery staple", encoded)
    assert not verify_password("wrong password", encoded)


def test_local_api_sessions_expire(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "api_session_ttl_seconds", -1)
    registration = client.post("/api/v1/auth/register", json={
        "email": "expired-session@example.invalid",
        "password": "StrongPassword123!",
        "name": "Expired Session",
        "brand": "BUSINESS",
    })
    assert registration.status_code == 201
    token = registration.json()["access_token"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_database_rate_limit_is_shared_and_enforced(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    request = Request({"type": "http", "client": ("127.0.0.1", 1234)})
    monkeypatch.setattr(rate_limit, "SessionLocal", session_factory)
    monkeypatch.setattr(settings, "app_env", "production")

    rate_limit.enforce_rate_limit(request, "test-bucket", 2)
    rate_limit.enforce_rate_limit(request, "test-bucket", 2)
    with pytest.raises(HTTPException) as error:
        rate_limit.enforce_rate_limit(request, "test-bucket", 2)
    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"] == "60"


def test_supabase_email_confirmation_is_required(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    class RemoteResponse:
        def __init__(self, payload: dict):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    remote = {
        "id": "supabase-unconfirmed",
        "email": "unconfirmed@example.invalid",
        "email_confirmed_at": None,
        "confirmed_at": None,
    }
    monkeypatch.setattr(settings, "supabase_url", "https://supabase.example.invalid")
    monkeypatch.setattr(settings, "supabase_publishable_key", "test-key")
    monkeypatch.setattr(settings, "auth0_domain", "")
    monkeypatch.setattr(
        "app.auth.httpx.get",
        lambda *args, **kwargs: RemoteResponse(remote),
    )
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer unconfirmed-token"},
    )
    assert response.status_code == 401

    remote.update({
        "id": "supabase-confirmed",
        "email": "confirmed@example.invalid",
        "email_confirmed_at": "2026-12-15T14:00:00Z",
        "confirmed_at": "2026-12-15T14:00:00Z",
        "user_metadata": {"brand": "HOME"},
    })
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer confirmed-token"},
    )
    assert response.status_code == 200
    organizations = client.get(
        "/api/v1/organizations",
        headers={"Authorization": "Bearer confirmed-token"},
    )
    assert organizations.status_code == 200
    assert organizations.json()[0]["brand"] == "HOME"


def test_verified_supabase_identity_migrates_legacy_auth0_link(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    class RemoteResponse:
        def __init__(self, payload: dict):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    remote = {
        "sub": "auth0-subject",
        "email": "migrated@example.invalid",
        "email_verified": True,
    }
    monkeypatch.setattr(settings, "supabase_url", "")
    monkeypatch.setattr(settings, "supabase_publishable_key", "")
    monkeypatch.setattr(settings, "auth0_domain", "auth0.example.invalid")
    monkeypatch.setattr(
        "app.auth.httpx.get",
        lambda *args, **kwargs: RemoteResponse(remote),
    )
    assert client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer auth0-token"},
    ).status_code == 200

    remote.clear()
    remote.update({
        "id": "supabase-subject",
        "email": "migrated@example.invalid",
        "email_confirmed_at": "2026-12-15T14:00:00Z",
        "confirmed_at": "2026-12-15T14:00:00Z",
    })
    monkeypatch.setattr(settings, "supabase_url", "https://supabase.example.invalid")
    monkeypatch.setattr(settings, "supabase_publishable_key", "test-key")
    monkeypatch.setattr(settings, "auth0_domain", "")
    session_response = client.post(
        "/api/v1/auth/session",
        headers={"Authorization": "Bearer supabase-token"},
    )
    assert session_response.status_code == 200
    assert session_response.json()["access_token"]
    assert client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer supabase-token"},
    ).status_code == 200


def test_domain_events_are_recorded_and_tenant_scoped(client: TestClient):
    _, organization, headers = _account(client, "events@example.invalid")
    response = client.post("/api/v1/properties", headers=headers, json={
        "name": "Event property", "brand": "BUSINESS",
    })
    assert response.status_code == 201
    events = client.get("/api/v1/domain-events?event_type=property.created", headers=headers)
    assert events.status_code == 200
    assert events.json()[0]["organization_id"] == organization["id"]
    assert events.json()[0]["aggregate_type"] == "property"
    assert events.json()[0]["payload"]["name"] == "Event property"


def test_agency_crm_pipeline_and_mandate_are_tenant_scoped(client: TestClient):
    _, organization, headers = _account(client, "agency@example.invalid", brand="AGENCY")
    contact = client.post("/api/v1/agency/contacts", headers=headers, json={
        "full_name": "Alice Owner", "email": "alice@example.invalid", "contact_type": "owner",
    })
    assert contact.status_code == 201
    property_response = client.post("/api/v1/properties", headers=headers, json={
        "name": "Agency asset", "brand": "AGENCY", "surface_m2": 80,
    })
    assert property_response.status_code == 201
    property_id = property_response.json()["id"]
    comparable = client.post("/api/v1/agency/comparables", headers=headers, json={
        "property_id": property_id, "source": "DVF", "city": "Paris",
        "surface_m2": 75, "sale_price": 300000,
    })
    assert comparable.status_code == 201
    estimate = client.post("/api/v1/agency/estimates", headers=headers, json={
        "property_id": property_id,
    })
    assert estimate.status_code == 201
    assert estimate.json()["central_value"] == 320000
    assert estimate.json()["confidence"] == "low"
    opportunity = client.post("/api/v1/agency/opportunities", headers=headers, json={
        "title": "Exclusive listing", "contact_id": contact.json()["id"],
        "property_id": property_id, "stage": "mandate",
    })
    assert opportunity.status_code == 201
    mandate = client.post("/api/v1/agency/mandates", headers=headers, json={
        "property_id": property_id, "contact_id": contact.json()["id"],
        "mandate_type": "exclusive", "status": "active",
    })
    assert mandate.status_code == 201
    assert len(client.get("/api/v1/agency/contacts", headers=headers).json()) == 1
    assert len(client.get("/api/v1/agency/opportunities", headers=headers).json()) == 1
    assert len(client.get("/api/v1/agency/mandates", headers=headers).json()) == 1
    compliance = client.post("/api/v1/agency/compliance-checks", headers=headers, json={
        "mandate_id": mandate.json()["id"],
        "check_type": "mandate_document",
        "due_date": "2026-12-20",
    })
    assert compliance.status_code == 201
    assert client.patch(
        f"/api/v1/agency/compliance-checks/{compliance.json()['id']}",
        headers=headers,
        json={
            "mandate_id": mandate.json()["id"],
            "check_type": "mandate_document",
            "status": "completed",
        },
    ).status_code == 200
    appointment = client.post("/api/v1/agency/appointments", headers=headers, json={
        "title": "Visite du bien", "property_id": property_id,
        "contact_id": contact.json()["id"], "opportunity_id": opportunity.json()["id"],
        "starts_at": "2026-12-10T10:00:00", "ends_at": "2026-12-10T11:00:00",
    })
    assert appointment.status_code == 201
    assert client.get("/api/v1/agency/appointments?status=scheduled", headers=headers).json()[0]["id"] == appointment.json()["id"]
    signature = client.post("/api/v1/agency/signatures", headers=headers, json={
        "title": "Mandat à signer", "mandate_id": mandate.json()["id"],
        "opportunity_id": opportunity.json()["id"],
        "recipients": [{"full_name": "Alice Owner", "email": "alice@example.invalid"}],
    })
    assert signature.status_code == 201
    sent = client.post(f"/api/v1/agency/signatures/{signature.json()['id']}/send", headers=headers)
    assert sent.status_code == 200
    recipient_id = sent.json()["recipients"][0]["id"]
    signed = client.patch(
        f"/api/v1/agency/signatures/{signature.json()['id']}/recipients/{recipient_id}?status=signed",
        headers=headers,
    )
    assert signed.status_code == 200
    assert client.get("/api/v1/agency/signatures?status=signed", headers=headers).json()[0]["status"] == "signed"
    listing = client.post("/api/v1/agency/listings", headers=headers, json={
        "property_id": property_id, "mandate_id": mandate.json()["id"],
        "title": "Appartement à vendre", "asking_price": 320000,
    })
    assert listing.status_code == 201
    publication = client.post(
        f"/api/v1/agency/listings/{listing.json()['id']}/publications",
        headers=headers, json={"portal": "site-agence"},
    )
    assert publication.status_code == 201
    published = client.post(
        f"/api/v1/agency/listings/{listing.json()['id']}/publications/{publication.json()['id']}/publish",
        headers=headers,
    )
    assert published.status_code == 200
    assert published.json()["status"] == "published"
    sequence = client.post("/api/v1/agency/lead-sequences", headers=headers, json={
        "name": "Relance vendeur", "steps": [
            {"title": "Appeler le vendeur", "delay_days": 0, "priority": "high"},
            {"title": "Envoyer le compte rendu", "delay_days": 2},
        ],
    })
    assert sequence.status_code == 201
    enrollment = client.post("/api/v1/agency/lead-enrollments", headers=headers, json={
        "sequence_id": sequence.json()["id"], "contact_id": contact.json()["id"],
        "opportunity_id": opportunity.json()["id"],
    })
    assert enrollment.status_code == 201
    advanced = client.post(
        f"/api/v1/agency/lead-enrollments/{enrollment.json()['id']}/advance",
        headers=headers,
    )
    assert advanced.status_code == 200
    assert advanced.json()["current_step"] == 1
    dashboard = client.get("/api/v1/agency/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["active_mandate_count"] == 1
    assert dashboard.json()["pipeline_amount"] == 0
    assert dashboard.json()["stage_counts"] == {"mandate": 1}
    assert dashboard.json()["conversion_rate"] is None
    action_plan = client.get(
        "/api/v1/agency/action-plan?as_of=2026-12-01&horizon_days=30",
        headers=headers,
    )
    assert action_plan.status_code == 200
    assert action_plan.json()["count"] >= 1
    assert any(item["kind"] == "appointment" for item in action_plan.json()["actions"])
    task = client.post("/api/v1/agency/tasks", headers=headers, json={
        "title": "Relancer le propriétaire", "contact_id": contact.json()["id"],
        "opportunity_id": opportunity.json()["id"], "priority": "high",
    })
    assert task.status_code == 201
    assert client.get("/api/v1/agency/tasks?status=open", headers=headers).json()[0]["title"] == "Relancer le propriétaire"
    analytics = client.get("/api/v1/analytics/agency", headers=headers)
    assert analytics.status_code == 200
    assert analytics.json()["sales"]["opportunities"] == 1
    assert analytics.json()["listings"]["published_publications"] == 1
    assert analytics.json()["operations"]["open_tasks"] == 2
    assert client.delete(
        f"/api/v1/organizations/{organization['id']}",
        headers=headers,
    ).status_code == 204


def test_agency_routes_reject_non_agency_organizations(client: TestClient):
    _, _, headers = _account(client, "business-agency@example.invalid", brand="BUSINESS")
    response = client.get("/api/v1/agency/contacts", headers=headers)
    assert response.status_code == 403


def test_agency_stripe_catalog_is_recommended_for_agency(client: TestClient):
    _, _, headers = _account(client, "agency-billing@example.invalid", brand="AGENCY")
    plans = client.get("/api/v1/billing/plans", headers=headers)
    assert plans.status_code == 200
    assert any(item["plan"] == "agency-pro" and item["recommended"] for item in plans.json())


def test_tenant_context_protects_properties(client: TestClient):
    registration = client.post("/api/v1/auth/register", json={
        "email": "test@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "Test organization",
        "brand": "BUSINESS",
    })
    assert registration.status_code == 201
    token = registration.json()["access_token"]
    organization = client.get(
        "/api/v1/organizations",
        headers={"Authorization": f"Bearer {token}"},
    ).json()[0]
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Organization-ID": str(organization["id"]),
    }
    assert client.get("/api/v1/properties").status_code == 401
    created = client.post("/api/v1/properties", headers=headers, json={
        "name": "Protected property",
        "brand": "BUSINESS",
        "surface_m2": 100,
    })
    assert created.status_code == 201
    assert client.get("/api/v1/properties", headers=headers).json()[0]["name"] == "Protected property"


def test_accounting_connector_is_tenant_scoped_and_dry_run_is_idempotent(client: TestClient):
    registration = client.post("/api/v1/auth/register", json={
        "email": "accounting@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "Accounting organization",
        "brand": "BUSINESS",
    })
    token = registration.json()["access_token"]
    organization = client.get(
        "/api/v1/organizations", headers={"Authorization": f"Bearer {token}"},
    ).json()[0]
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Organization-ID": str(organization["id"]),
    }

    configured = client.put("/api/v1/accounting/connector", headers=headers, json={
        "provider": "unknown-provider",
        "status": "configured",
        "configuration": {"company_id": "demo"},
    })
    assert configured.status_code == 200
    assert configured.json()["configuration"] == {"company_id": "demo"}

    sync_headers = {**headers, "X-Idempotency-Key": "dry-run-1"}
    first = client.post("/api/v1/accounting/sync/dry-run", headers=sync_headers, json={})
    assert first.status_code == 422
    assert first.json()["code"] == "unsupported_provider"
    replay = client.post("/api/v1/accounting/sync/dry-run", headers=sync_headers, json={})
    assert replay.status_code == 422
    assert replay.json() == first.json()
    conflict = client.post("/api/v1/accounting/sync/dry-run", headers=sync_headers, json={
        "provider": "different-provider",
    })
    assert conflict.status_code == 409
    history = client.get("/api/v1/accounting/sync/history", headers=headers)
    assert history.status_code == 200
    assert history.json()[0]["idempotency_key"] == "dry-run-1"

    audit = client.get("/api/v1/audit-logs", headers=headers)
    assert audit.status_code == 200
    assert any(item["action"] == "accounting.sync.dry_run" for item in audit.json())


def test_accounting_configuration_rejects_non_admin(client: TestClient):
    registration = client.post("/api/v1/auth/register", json={
        "email": "accounting-manager@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "Accounting manager organization",
        "brand": "BUSINESS",
    })
    token = registration.json()["access_token"]
    organization = client.get(
        "/api/v1/organizations", headers={"Authorization": f"Bearer {token}"},
    ).json()[0]
    invited = client.post(f"/api/v1/organizations/{organization['id']}/members", headers={
        "Authorization": f"Bearer {token}",
    }, json={"email": "collaborator@example.invalid", "role": "collaborator"})
    assert invited.status_code == 404
    collaborator = client.post("/api/v1/auth/register", json={
        "email": "collaborator@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "Separate organization",
        "brand": "BUSINESS",
    })
    collaborator_token = collaborator.json()["access_token"]
    invited = client.post(f"/api/v1/organizations/{organization['id']}/members", headers={
        "Authorization": f"Bearer {token}",
    }, json={"email": "collaborator@example.invalid", "role": "collaborateur"})
    assert invited.status_code == 201
    headers = {
        "Authorization": f"Bearer {collaborator_token}",
        "X-Organization-ID": str(organization["id"]),
    }
    assert client.put("/api/v1/accounting/connector", headers=headers, json={
        "provider": "unknown-provider",
    }).status_code == 403


def test_sage_oauth_status_does_not_expose_secrets(client: TestClient):
    _, _, headers = _account(client, "sage-status@example.invalid")
    response = client.get("/api/v1/accounting/oauth/status", headers=headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "sage"
    assert payload["configured"] is False
    assert "sage_client_secret" not in response.text


def test_sage_oauth_start_requires_server_configuration(client: TestClient):
    _, _, headers = _account(client, "sage-start@example.invalid")
    response = client.get("/api/v1/accounting/oauth/start", headers=headers)
    assert response.status_code == 503
    assert "client_secret" not in response.text


def test_dashboard_converts_expenses_using_exchange_rates(client: TestClient):
    registration = client.post("/api/v1/auth/register", json={
        "email": "currency@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "Currency organization",
        "brand": "BUSINESS",
    })
    token = registration.json()["access_token"]
    organization = client.get(
        "/api/v1/organizations",
        headers={"Authorization": f"Bearer {token}"},
    ).json()[0]
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Organization-ID": str(organization["id"]),
    }
    property_response = client.post("/api/v1/properties", headers=headers, json={
        "name": "Currency property",
        "brand": "BUSINESS",
        "surface_m2": 100,
    })
    property_id = property_response.json()["id"]
    assert client.post("/api/v1/expenses", headers=headers, json={
        "property_id": property_id,
        "category": "Énergie",
        "amount": 100,
        "currency": "USD",
    }).status_code == 201
    assert client.post("/api/v1/finance/exchange-rates", headers=headers, json={
        "base_currency": "USD",
        "quote_currency": "EUR",
        "rate": 0.9,
        "effective_date": "2026-01-01",
    }).status_code == 201
    summary = client.get("/api/v1/dashboard/summary?brand=BUSINESS&currency=EUR", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["total_expenses"] == 90
    assert summary.json()["excluded_currency_count"] == 0


def test_home_and_business_modules_and_organization_deletion(client: TestClient):
    registration = client.post("/api/v1/auth/register", json={
        "email": "modules@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "Modules organization",
        "brand": "HOME",
    })
    token = registration.json()["access_token"]
    organization = client.get("/api/v1/organizations", headers={"Authorization": f"Bearer {token}"}).json()[0]
    headers = {"Authorization": f"Bearer {token}", "X-Organization-ID": str(organization["id"])}
    property_id = client.post("/api/v1/properties", headers=headers, json={
        "name": "Rental property", "brand": "HOME", "surface_m2": 80,
    }).json()["id"]
    lease = client.post("/api/v1/home/leases", headers=headers, json={
        "property_id": property_id, "tenant_name": "Tenant", "monthly_rent": 900,
        "currency": "usd", "start_date": "2026-01-01",
    })
    assert lease.status_code == 201
    lease_id = lease.json()["id"]
    assert lease.json()["currency"] == "USD"
    assert client.post("/api/v1/home/leases", headers=headers, json={
        "property_id": property_id, "tenant_name": "Invalid", "monthly_rent": 900,
        "start_date": "2026-03-01", "end_date": "2026-02-01",
    }).status_code == 422
    assert client.patch(f"/api/v1/home/leases/{lease_id}", headers=headers, json={
        "end_date": "2025-12-31",
    }).status_code == 422
    assert client.patch(f"/api/v1/home/leases/{lease_id}", headers=headers, json={
        "monthly_rent": 950,
    }).status_code == 200
    business_cost = client.post("/api/v1/business/costs", headers=headers, json={
        "activity": "Operations", "employee_count": 4, "amount": 1200,
        "currency": "usd", "period_start": "2026-01-01", "period_end": "2026-01-31",
    })
    assert business_cost.status_code == 201
    business_cost_id = business_cost.json()["id"]
    assert business_cost.json()["currency"] == "USD"
    assert client.post("/api/v1/business/costs", headers=headers, json={
        "activity": "Invalid", "amount": 100, "period_start": "2026-02-01", "period_end": "2026-01-01",
    }).status_code == 422
    assert client.patch(f"/api/v1/business/costs/{business_cost_id}", headers=headers, json={
        "period_start": "2026-03-01", "period_end": "2026-02-01",
    }).status_code == 422
    assert client.patch(f"/api/v1/business/costs/{business_cost_id}", headers=headers, json={
        "amount": 1300,
    }).status_code == 200
    second_cost = client.post("/api/v1/business/costs", headers=headers, json={
        "activity": "Operations", "employee_count": 4, "amount": 800,
        "currency": "EUR", "period_start": "2026-02-01", "period_end": "2026-02-28",
    })
    assert second_cost.status_code == 201
    paged_costs = client.get("/api/v1/business/costs?limit=1&offset=0", headers=headers)
    assert [item["id"] for item in paged_costs.json()] == [second_cost.json()["id"]]
    next_cost_page = client.get("/api/v1/business/costs?limit=1&offset=1", headers=headers)
    assert [item["id"] for item in next_cost_page.json()] == [business_cost_id]
    business_summary = client.get("/api/v1/business/costs/summary", headers=headers)
    assert business_summary.json()["cost_per_employee"] == 200
    filtered_business_summary = client.get(
        "/api/v1/business/costs/summary?activity=Operations&start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
    )
    assert filtered_business_summary.status_code == 200
    assert client.delete(f"/api/v1/business/costs/{business_cost_id}", headers=headers).status_code == 204
    assert client.delete(f"/api/v1/organizations/{organization['id']}", headers=headers).status_code == 204
    assert client.get("/api/v1/organizations", headers=headers).json() == []


def test_password_reset_and_pdf_export(client: TestClient, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "expose_reset_tokens", True)
    registration = client.post("/api/v1/auth/register", json={
        "email": "reset@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "Reset organization",
        "brand": "HOME",
    })
    assert registration.status_code == 201
    requested = client.post("/api/v1/auth/password-reset/request", json={
        "email": "reset@example.invalid",
    })
    assert requested.status_code == 202
    reset_token = requested.json()["reset_token"]
    assert reset_token
    confirmed = client.post("/api/v1/auth/password-reset/confirm", json={
        "token": reset_token,
        "password": "New-Temporary-Password!",
    })
    assert confirmed.status_code == 200
    assert client.post("/api/v1/auth/login", json={
        "email": "reset@example.invalid",
        "password": "New-Temporary-Password!",
    }).status_code == 200
    organization = client.get(
        "/api/v1/organizations",
        headers={"Authorization": f"Bearer {confirmed.json()['access_token']}"},
    ).json()[0]
    headers = {
        "Authorization": f"Bearer {confirmed.json()['access_token']}",
        "X-Organization-ID": str(organization["id"]),
    }
    pdf = client.get("/api/v1/exports/properties.pdf?brand=HOME", headers=headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"


def test_mfa_setup_requires_code_for_login(client: TestClient):
    registration = client.post("/api/v1/auth/register", json={
        "email": "mfa@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "MFA organization",
        "brand": "BUSINESS",
    })
    token = registration.json()["access_token"]
    setup = client.post("/api/v1/auth/mfa/setup", headers={"Authorization": f"Bearer {token}"})
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    counter = int(time.time() // 30)
    digest = hmac.new(
        base64.b32decode(secret),
        struct.pack(">Q", counter),
        hashlib.sha1,
    ).digest()
    offset = digest[-1] & 15
    code = f"{(struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7fffffff) % 1_000_000:06d}"
    assert client.post("/api/v1/auth/mfa/enable", params={"code": code},
                       headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert client.post("/api/v1/auth/login", json={
        "email": "mfa@example.invalid",
        "password": "Temporary-V1-Password!",
    }).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": "mfa@example.invalid",
        "password": "Temporary-V1-Password!",
        "mfa_code": code,
    }).status_code == 200


def test_dashboard_converts_historic_exchange_rate(client: TestClient):
    registration = client.post("/api/v1/auth/register", json={
        "email": "finance@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "Finance organization",
        "brand": "BUSINESS",
    })
    token = registration.json()["access_token"]
    organization = client.get(
        "/api/v1/organizations",
        headers={"Authorization": f"Bearer {token}"},
    ).json()[0]
    headers = {"Authorization": f"Bearer {token}", "X-Organization-ID": str(organization["id"])}
    property_response = client.post("/api/v1/properties", headers=headers, json={
        "name": "Currency property", "brand": "BUSINESS", "surface_m2": 100,
    })
    property_id = property_response.json()["id"]
    assert client.post("/api/v1/expenses", headers=headers, json={
        "property_id": property_id, "category": "Energy", "amount": 100,
        "currency": "USD", "expense_date": "2026-01-15",
    }).status_code == 201
    assert client.post("/api/v1/finance/exchange-rates", headers=headers, json={
        "base_currency": "USD", "quote_currency": "EUR", "rate": 0.9,
        "effective_date": "2026-01-01",
    }).status_code == 201
    summary = client.get("/api/v1/dashboard/summary?brand=BUSINESS&currency=EUR", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["total_expenses"] == 90
    assert summary.json()["excluded_currency_count"] == 0


def test_audit_log_endpoint_is_admin_only_and_paginated(client: TestClient):
    registration = client.post("/api/v1/auth/register", json={
        "email": "audit@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "Audit organization",
        "brand": "BUSINESS",
    })
    token = registration.json()["access_token"]
    organization = client.get(
        "/api/v1/organizations",
        headers={"Authorization": f"Bearer {token}"},
    ).json()[0]
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Organization-ID": str(organization["id"]),
    }
    assert client.get("/api/v1/audit-logs").status_code == 401
    assert client.post("/api/v1/properties", headers=headers, json={
        "name": "Audited property",
        "brand": "BUSINESS",
        "surface_m2": 100,
    }).status_code == 201
    logs = client.get("/api/v1/audit-logs?limit=1", headers=headers)
    assert logs.status_code == 200
    assert len(logs.json()) == 1
    assert logs.json()[0]["action"] == "create"
    assert logs.json()[0]["resource_type"] == "property"


def test_tenant_service_requests_are_scoped_to_their_lease(client: TestClient):
    _, organization, headers = _account(client, "requester@example.invalid")
    property_response = client.post("/api/v1/properties", headers=headers, json={"name": "Rental home"})
    assert property_response.status_code == 201
    property_id = property_response.json()["id"]
    lease = client.post("/api/v1/home/leases", headers=headers, json={
        "property_id": property_id,
        "tenant_name": "Requester",
        "tenant_email": "requester@example.invalid",
        "monthly_rent": 1200,
        "start_date": "2026-01-01",
    })
    assert lease.status_code == 201
    created = client.post("/api/v1/portals/tenant/requests", headers=headers, json={
        "property_id": property_id,
        "title": "Fuite sous évier",
        "description": "L'eau goutte depuis ce matin.",
        "category": "plumbing",
        "priority": "high",
    })
    assert created.status_code == 201
    assert created.json()["lease_id"] == lease.json()["id"]
    listed = client.get("/api/v1/portals/tenant/requests", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [created.json()["id"]]
    assert listed.json()[0]["organization_id"] == organization["id"]


def test_tenant_service_requests_reject_invalid_values_and_unowned_properties(client: TestClient):
    _, _, headers = _account(client, "request-validation@example.invalid")
    invalid = client.post("/api/v1/portals/tenant/requests", headers=headers, json={
        "property_id": 999999,
        "title": "Invalid request",
        "category": "invalid",
        "priority": "critical",
    })
    assert invalid.status_code == 422
    unowned = client.post("/api/v1/portals/tenant/requests", headers=headers, json={
        "property_id": 999999,
        "title": "Unknown property",
        "category": "other",
    })
    assert unowned.status_code == 404


def test_staff_can_list_and_update_service_requests(client: TestClient):
    _, _, headers = _account(client, "staff-requests@example.invalid")
    property_response = client.post("/api/v1/properties", headers=headers, json={"name": "Staff property"})
    property_id = property_response.json()["id"]
    lease = client.post("/api/v1/home/leases", headers=headers, json={
        "property_id": property_id,
        "tenant_name": "Tenant",
        "tenant_email": "staff-requests@example.invalid",
        "monthly_rent": 900,
        "start_date": "2026-01-01",
    })
    request = client.post("/api/v1/portals/tenant/requests", headers=headers, json={
        "property_id": property_id,
        "lease_id": lease.json()["id"],
        "title": "Chauffage en panne",
        "category": "heating",
    })
    listed = client.get("/api/v1/portals/staff/requests", headers=headers)
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == request.json()["id"]
    updated = client.patch(
        f"/api/v1/portals/staff/requests/{request.json()['id']}",
        headers=headers,
        json={"status": "in_progress", "priority": "urgent"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "in_progress"
    assert updated.json()["priority"] == "urgent"


def test_staff_service_requests_are_organization_scoped(client: TestClient):
    _, _, first_headers = _account(client, "first-staff@example.invalid")
    _, _, second_headers = _account(client, "second-staff@example.invalid")
    property_response = client.post("/api/v1/properties", headers=first_headers, json={"name": "Private property"})
    property_id = property_response.json()["id"]
    lease = client.post("/api/v1/home/leases", headers=first_headers, json={
        "property_id": property_id,
        "tenant_name": "First tenant",
        "tenant_email": "first-staff@example.invalid",
        "monthly_rent": 800,
        "start_date": "2026-01-01",
    })
    request = client.post("/api/v1/portals/tenant/requests", headers=first_headers, json={
        "property_id": property_id, "lease_id": lease.json()["id"],
        "title": "Private request", "category": "other",
    })
    assert client.get("/api/v1/portals/staff/requests", headers=second_headers).json() == []
    assert client.patch(
        f"/api/v1/portals/staff/requests/{request.json()['id']}",
        headers=second_headers, json={"status": "closed"},
    ).status_code == 404


def test_stakeholder_interactions_capture_follow_up_and_isolation(client: TestClient):
    _, _, first_headers = _account(client, "stakeholder-first@example.invalid")
    _, _, second_headers = _account(client, "stakeholder-second@example.invalid")
    property_response = client.post("/api/v1/properties", headers=first_headers, json={"name": "Stakeholder property"})
    property_id = property_response.json()["id"]
    created = client.post("/api/v1/stakeholder-interactions", headers=first_headers, json={
        "property_id": property_id,
        "stakeholder_type": "insurer",
        "stakeholder_name": "Assureur pilote",
        "contact_email": "sinistres@example.invalid",
        "channel": "email",
        "direction": "outbound",
        "subject": "Déclaration de dégât des eaux",
        "message": "Pièces justificatives transmises.",
        "status": "waiting",
        "next_action_date": "2027-01-05",
    })
    assert created.status_code == 201
    assert created.json()["status"] == "waiting"
    assert client.get("/api/v1/stakeholder-interactions", headers=first_headers).json()[0]["stakeholder_type"] == "insurer"
    assert client.get("/api/v1/stakeholder-interactions", headers=second_headers).json() == []
    assert client.patch(
        f"/api/v1/stakeholder-interactions/{created.json()['id']}",
        headers=second_headers,
        json={"status": "resolved"},
    ).status_code == 404
    updated = client.patch(
        f"/api/v1/stakeholder-interactions/{created.json()['id']}",
        headers=first_headers,
        json={"status": "resolved", "next_action_date": None},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "resolved"


def test_expense_validation_and_tenant_isolation(client: TestClient):
    _, _, first_headers = _account(client, "expense-validation-first@example.invalid")
    _, _, second_headers = _account(client, "expense-validation-second@example.invalid")
    property_response = client.post("/api/v1/properties", headers=first_headers, json={"name": "Expense asset"})
    assert property_response.status_code == 201
    property_id = property_response.json()["id"]

    base = {"property_id": property_id, "category": "Maintenance", "amount": 100}
    for invalid in (
        {"currency": "EU"},
        {"period_start": "2026-03-10", "period_end": "2026-03-01"},
        {"expense_date": "2026-03-10", "payment_date": "2026-03-01"},
        {"status": "draft"},
        {"amount_excl_tax": 101},
    ):
        assert client.post("/api/v1/expenses", headers=first_headers, json={**base, **invalid}).status_code == 422

    created = client.post("/api/v1/expenses", headers=first_headers, json={**base, "currency": "usd", "status": "planned"})
    assert created.status_code == 201
    assert created.json()["currency"] == "USD"
    expense_id = created.json()["id"]
    assert client.patch(
        f"/api/v1/expenses/{expense_id}", headers=first_headers,
        json={"expense_date": "2026-03-10", "payment_date": "2026-03-01"},
    ).status_code == 422
    assert client.patch(
        f"/api/v1/expenses/{expense_id}", headers=second_headers, json={"amount": 200}
    ).status_code == 404
    assert client.delete(f"/api/v1/expenses/{expense_id}", headers=second_headers).status_code == 404
    assert client.get("/api/v1/expenses", headers=second_headers).json() == []


def _account(client: TestClient, email: str = "coverage@example.invalid", brand: str = "BUSINESS"):
    response = client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "Temporary-V1-Password!",
        "organization_name": "Coverage organization",
        "brand": brand,
    })
    assert response.status_code == 201
    token = response.json()["access_token"]
    organization = client.get(
        "/api/v1/organizations",
        headers={"Authorization": f"Bearer {token}"},
    ).json()[0]
    return token, organization, {
        "Authorization": f"Bearer {token}",
        "X-Organization-ID": str(organization["id"]),
    }


def test_geocoding_is_on_demand_and_rate_limited(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    _, _, headers = _account(client, "geocoding@example.invalid")

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'[{"display_name":"Nantes, France","lat":"47.2184","lon":"-1.5536","osm_type":"node","osm_id":"1"}]'

    monkeypatch.setattr("app.routers.properties.urlopen", lambda *_args, **_kwargs: FakeResponse())
    from app.routers import properties
    properties._last_geocoding_request = 0
    response = client.get("/api/v1/properties/geocode?query=Nantes", headers=headers)
    assert response.status_code == 200
    assert response.json()[0]["latitude"] == 47.2184
    assert client.get("/api/v1/properties/geocode?query=Nantes", headers=headers).status_code == 429


def test_production_documents_require_private_storage(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    _, _, headers = _account(client, "storage-production@example.invalid")
    from app.config import settings
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "document_storage_provider", "auto")
    monkeypatch.setattr(settings, "supabase_url", "")
    monkeypatch.setattr(settings, "supabase_service_role_key", "")
    response = client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": ("note.txt", io.BytesIO(b"private note"), "text/plain")},
    )
    assert response.status_code == 503


def test_crud_and_operational_modules(client: TestClient):
    token, organization, headers = _account(client)
    organization_id = organization["id"]

    site = client.post(f"/api/v1/organizations/{organization_id}/sites", headers=headers, json={
        "name": "Main site", "code": "MAIN", "site_type": "residential",
    })
    assert site.status_code == 201
    site_id = site.json()["id"]
    duplicate_site = client.post(f"/api/v1/organizations/{organization_id}/sites", headers=headers, json={
        "name": "Duplicate code", "code": "main", "site_type": "office",
    })
    assert duplicate_site.status_code == 409
    child_site = client.post(f"/api/v1/organizations/{organization_id}/sites", headers=headers, json={
        "name": "Child site", "code": "CHILD", "parent_id": site_id,
    })
    assert child_site.status_code == 201
    child_id = child_site.json()["id"]
    assert client.patch(f"/api/v1/organizations/{organization_id}/sites/{site_id}", headers=headers, json={
        "parent_id": child_id,
    }).status_code == 400
    assert client.get(f"/api/v1/organizations/{organization_id}/sites", headers=headers).status_code == 200
    property_response = client.post("/api/v1/properties", headers=headers, json={
        "name": "Complete property", "brand": "business", "site_id": site_id,
        "property_type": "Appartement", "city": "Paris", "surface_m2": 120,
    })
    assert property_response.status_code == 201
    property_id = property_response.json()["id"]
    assert client.get(f"/api/v1/sites/{site_id}/properties", headers=headers).status_code == 200

    contract = client.post("/api/v1/contracts", headers=headers, json={
        "property_id": property_id, "contract_type": "maintenance",
        "reference": "CTR-1", "end_date": "2027-12-20", "amount": 100,
    })
    assert contract.status_code == 201
    assert client.get("/api/v1/contracts/upcoming?days=730", headers=headers).status_code == 200
    contract_id = contract.json()["id"]
    assert client.get("/api/v1/contracts?expiring_within_days=90", headers=headers).status_code == 200
    assert client.patch(f"/api/v1/contracts/{contract_id}", headers=headers, json={
        "currency": "usd",
    }).json()["currency"] == "USD"
    assert client.get("/api/v1/alerts?days=730", headers=headers).json()
    assert client.patch(f"/api/v1/contracts/{contract_id}", headers=headers, json={
        "status": "suspended",
    }).status_code == 200
    assert client.patch(f"/api/v1/contracts/{contract_id}", headers=headers, json={
        "start_date": "2027-01-01", "end_date": "2026-01-01",
    }).status_code == 422

    energy = client.post("/api/v1/energy", headers=headers, json={
        "property_id": property_id, "energy_type": "electricity",
        "consumption": 1200, "unit": "kWh", "period_start": "2026-01-01",
        "period_end": "2026-01-31", "currency": "eur",
    })
    assert energy.status_code == 201
    assigned_user_id = client.get("/api/v1/auth/me", headers=headers).json()["id"]
    maintenance = client.post("/api/v1/maintenance", headers=headers, json={
        "property_id": property_id, "title": "Boiler check", "due_date": "2026-12-10",
        "estimated_cost": 250, "currency": "eur", "assigned_user_id": assigned_user_id,
    })
    assert maintenance.status_code == 201
    assert maintenance.json()["assigned_user_id"] == assigned_user_id
    assert client.patch(f"/api/v1/maintenance/{maintenance.json()['id']}", headers=headers, json={
        "property_id": property_id, "title": "Boiler check", "status": "completed",
        "currency": "EUR",
    }).status_code == 200
    loan = client.post("/api/v1/home/loans", headers=headers, json={
        "property_id": property_id, "name": "Mortgage", "principal": 100000,
        "outstanding_principal": 90000, "annual_rate": 4, "monthly_payment": 800,
        "next_payment_date": "2026-12-15", "currency": "eur",
    })
    assert loan.status_code == 201
    lease = client.post("/api/v1/home/leases", headers=headers, json={
        "property_id": property_id, "tenant_name": "Tenant",
        "monthly_rent": 1200, "start_date": "2026-01-01", "currency": "eur",
    })
    assert lease.status_code == 201
    charge = client.post("/api/v1/rental-ledger/charges", headers=headers, json={
        "lease_id": lease.json()["id"], "period_start": "2026-12-01",
        "period_end": "2026-12-31", "due_date": "2026-12-05",
        "rent_amount": 1200, "charges_amount": 100,
    })
    assert charge.status_code == 201
    payment = client.post("/api/v1/rental-ledger/payments", headers=headers, json={
        "charge_id": charge.json()["id"], "amount": 1300,
        "paid_at": "2026-12-05T10:00:00", "reference": "VIR-DEC",
    })
    assert payment.status_code == 201
    receipt = client.get(
        f"/api/v1/rental-ledger/payments/{payment.json()['id']}/receipt",
        headers=headers,
    )
    assert receipt.status_code == 200
    assert receipt.headers["content-type"] == "application/pdf"
    indexation = client.post(
        f"/api/v1/rental-ledger/leases/{lease.json()['id']}/indexation"
        "?old_index=100&new_index=103&effective_date=2027-01-01",
        headers=headers,
    )
    assert indexation.status_code == 200
    assert indexation.json()["new_monthly_rent"] == 1236
    assert client.get("/api/v1/rental-ledger/charges?status=paid", headers=headers).json()[0]["id"] == charge.json()["id"]
    assert client.get("/api/v1/rental-ledger/summary", headers=headers).json()["paid_amount"] == 1300
    owner_portal = client.get("/api/v1/portals/owner/overview", headers=headers)
    assert owner_portal.status_code == 200
    assert owner_portal.json()["role"] == "owner"
    assert owner_portal.json()["capabilities"]["view_financials"] is True
    assert owner_portal.json()["summary"]["paid_total"] == 1300
    observability = client.get("/api/v1/operations/observability", headers=headers)
    assert observability.status_code == 200
    assert observability.json()["data"]["active_properties"] == 1
    compliance = client.get("/api/v1/operations/compliance-readiness", headers=headers)
    assert compliance.status_code == 200
    assert compliance.json()["checks"]["personal_data_export"]["ready"] is True
    assert compliance.json()["overall_ready"] is False
    fiscal = client.get("/api/v1/rental-ledger/fiscal-summary?year=2026", headers=headers)
    assert fiscal.status_code == 200
    assert fiscal.json()["billed_total"] == 1300
    assert fiscal.json()["collected_total"] == 1300
    assert fiscal.json()["outstanding_total"] == 0
    overdue_charge = client.post("/api/v1/rental-ledger/charges", headers=headers, json={
        "lease_id": lease.json()["id"], "period_start": "2026-11-01",
        "period_end": "2026-11-30", "due_date": "2026-11-05",
        "rent_amount": 1200,
    })
    assert overdue_charge.status_code == 201
    reconciled = client.post(
        "/api/v1/rental-ledger/reconcile?as_of=2026-12-06",
        headers=headers,
    )
    assert reconciled.status_code == 200
    assert reconciled.json()["status_counts"]["overdue"] == 1
    arrears = client.get(
        "/api/v1/rental-ledger/arrears?as_of=2026-12-06",
        headers=headers,
    )
    assert arrears.status_code == 200
    assert arrears.json()[0]["outstanding_amount"] == 1200
    reminders = client.get(
        "/api/v1/rental-ledger/reminders/preview?as_of=2026-12-06",
        headers=headers,
    )
    assert reminders.status_code == 200
    assert reminders.json()["count"] == 1
    statement = client.get(
        "/api/v1/rental-ledger/owner-statement?start_date=2026-01-01&end_date=2026-12-31",
        headers=headers,
    )
    assert statement.status_code == 200
    assert statement.json()["totals"]["outstanding_amount"] == 1200
    assert client.get("/api/v1/exports/rent-charges.csv?brand=HOME", headers=headers).status_code == 200
    assert client.get("/api/v1/exports/rent-payments.xlsx?brand=HOME", headers=headers).status_code == 200
    charge_two = client.post("/api/v1/rental-ledger/charges", headers=headers, json={
        "lease_id": lease.json()["id"], "period_start": "2027-01-01",
        "period_end": "2027-01-31", "due_date": "2027-01-05",
        "rent_amount": 1200,
    })
    transaction = client.post("/api/v1/bank-reconciliation/transactions", headers=headers, json={
        "booking_date": "2027-01-05", "amount": 600, "label": "LOYER JANVIER",
    })
    assert transaction.status_code == 201
    matched = client.post(
        f"/api/v1/bank-reconciliation/transactions/{transaction.json()['id']}/match/{charge_two.json()['id']}",
        headers=headers,
    )
    assert matched.status_code == 200
    assert matched.json()["status"] == "matched"
    generated = client.post(
        "/api/v1/rental-ledger/generate?period_start=2027-02-01&due_day=5",
        headers=headers,
    )
    assert generated.status_code == 200
    assert generated.json()["created_count"] == 1
    repeat_generation = client.post(
        "/api/v1/rental-ledger/generate?period_start=2027-02-01&due_day=5",
        headers=headers,
    )
    assert repeat_generation.status_code == 200
    assert repeat_generation.json()["created_count"] == 0
    assert repeat_generation.json()["skipped_count"] == 1
    budget = client.get("/api/v1/home/budget?currency=EUR", headers=headers)
    assert budget.status_code == 200
    assert budget.json()["monthly_debt_service"] == 800
    assert budget.json()["monthly_interest_cost"] == 300
    assert budget.json()["monthly_principal_repayment"] == 500

    scenario = client.post("/api/v1/scenarios", headers=headers, json={
        "name": "Insulation", "property_id": property_id, "reference_cost": 1000,
        "estimated_cost": 600, "implementation_cost": 100,
    })
    assert scenario.status_code == 201
    assert scenario.json()["gross_saving"] == 400
    assert client.patch(f"/api/v1/scenarios/{scenario.json()['id']}", headers=headers, json={
        "name": "Insulation updated", "property_id": property_id,
        "reference_cost": 1000, "estimated_cost": 500,
    }).status_code == 200
    assert client.get("/api/v1/scenarios", headers=headers).status_code == 200
    comparison = client.post("/api/v1/scenarios/compare", headers=headers, json={
        "scenarios": [
            {"name": "Stay", "reference_cost": 1000, "estimated_cost": 900},
            {"name": "Move", "reference_cost": 1000, "estimated_cost": 700,
             "implementation_cost": 50, "transition_cost": 50},
        ],
    })
    assert comparison.status_code == 200
    assert comparison.json()[0]["name"] == "Move"
    assert client.get("/api/v1/assistant?question=costs", headers=headers).status_code == 200

    subscription = client.get("/api/v1/subscriptions/current", headers=headers)
    assert subscription.status_code == 200
    assert client.patch("/api/v1/subscriptions/current", headers=headers, json={
        "plan": "pro",
    }).status_code == 200


def test_scenario_costs_use_annual_recurring_and_horizon_formulas(client: TestClient):
    _, _, headers = _account(client, "scenario-formula@example.invalid")
    response = client.post("/api/v1/scenarios/compare", headers=headers, json={
        "scenarios": [
            {
                "name": "Two years",
                "reference_cost": 1200,
                "estimated_cost": 600,
                "implementation_cost": 300,
                "transition_cost": 100,
                "analysis_months": 24,
            },
            {
                "name": "No savings",
                "reference_cost": 500,
                "estimated_cost": 500,
                "implementation_cost": 10,
                "analysis_months": 24,
            },
            {
                "name": "Negative savings",
                "reference_cost": 400,
                "estimated_cost": 500,
                "analysis_months": 24,
            },
        ],
    })
    assert response.status_code == 200
    results = {item["name"]: item for item in response.json()}
    assert results["Two years"]["gross_saving"] == 1200
    assert results["Two years"]["net_saving"] == 800
    assert results["Two years"]["payback_months"] == 8
    assert results["No savings"]["gross_saving"] == 0
    assert results["No savings"]["net_saving"] == -10
    assert results["No savings"]["payback_months"] is None
    assert results["Negative savings"]["gross_saving"] == 0
    assert results["Negative savings"]["net_saving"] == 0
    assert results["Negative savings"]["payback_months"] is None

    saved = client.post("/api/v1/scenarios", headers=headers, json={
        "name": "Saved two years",
        "reference_cost": 1200,
        "estimated_cost": 600,
        "implementation_cost": 300,
        "transition_cost": 100,
        "analysis_months": 24,
    })
    assert saved.status_code == 201
    assert saved.json()["gross_saving"] == 1200
    assert saved.json()["net_saving"] == 800
    assert saved.json()["payback_months"] == 8


def test_scenario_name_and_status_reject_blank_values(client: TestClient):
    _, _, headers = _account(client, "scenario-validation@example.invalid")
    base = {"reference_cost": 100, "estimated_cost": 50}
    assert client.post("/api/v1/scenarios", headers=headers, json={**base, "name": " "}).status_code == 422
    assert client.post("/api/v1/scenarios", headers=headers, json={**base, "name": "Valid", "status": " "}).status_code == 422


def test_property_completeness_reports_stages_and_preserves_partial_crud(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    from app.config import settings
    monkeypatch.setattr(settings, "property_completeness_enabled", False)
    _, _, headers = _account(client, "property-completeness@example.invalid")

    partial = client.post("/api/v1/properties", headers=headers, json={"name": "Draft property"})
    assert partial.status_code == 201
    property_id = partial.json()["id"]
    incomplete = client.get(
        f"/api/v1/properties/{property_id}/completeness",
        headers=headers,
    )
    assert incomplete.status_code == 200
    assert incomplete.json() == {
        "score": 50.0,
        "missing_fields": [
            "city",
            "surface_m2",
            "address",
            "postal_code",
            "construction_year",
            "estimated_value",
        ],
        "stages": {
            "creation": {
                "status": "incomplete",
                "complete": False,
                "score": 60.0,
                "missing_fields": ["city", "surface_m2"],
            },
            "activation": {
                "status": "incomplete",
                "complete": False,
                "score": 50.0,
                "missing_fields": [
                    "city",
                    "surface_m2",
                    "address",
                    "postal_code",
                    "construction_year",
                    "estimated_value",
                ],
            },
        },
    }

    assert client.patch(
        f"/api/v1/properties/{property_id}",
        headers=headers,
        json={"name": "Updated draft"},
    ).status_code == 200

    complete = client.post("/api/v1/properties", headers=headers, json={
        "name": "Complete property",
        "brand": "BUSINESS",
        "property_type": "Appartement",
        "city": "Paris",
        "surface_m2": 120,
        "address": "1 rue de Paris",
        "postal_code": "75001",
        "country": "FR",
        "status": "vacant",
        "ownership_mode": "owned",
        "construction_year": 1990,
        "estimated_value": 450000,
    })
    assert complete.status_code == 201
    checklist = client.get(
        f"/api/v1/properties/{complete.json()['id']}/completeness",
        headers=headers,
    )
    assert checklist.status_code == 200
    assert checklist.json()["score"] == 100.0
    assert checklist.json()["missing_fields"] == []
    assert all(stage["status"] == "complete" for stage in checklist.json()["stages"].values())


def test_property_completeness_keeps_tenant_and_site_isolation(client: TestClient):
    _, _, first_headers = _account(client, "property-completeness-first@example.invalid")
    _, _, second_headers = _account(client, "property-completeness-second@example.invalid")
    created = client.post(
        "/api/v1/properties",
        headers=first_headers,
        json={"name": "Private draft"},
    )
    assert created.status_code == 201
    property_id = created.json()["id"]
    assert client.get(
        f"/api/v1/properties/{property_id}/completeness",
        headers=second_headers,
    ).status_code == 404


def test_documents_imports_recommendations_and_property_lifecycle(client: TestClient, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "supabase_url", "")
    monkeypatch.setattr(settings, "supabase_service_role_key", "")
    _, organization, headers = _account(client, "modules-coverage@example.invalid")
    organization_id = organization["id"]
    csv_content = b"name,brand,city,surface_m2\nImported, BUSINESS, Lyon,90\n,HOME,Lille,20\n"
    imported = client.post(
        "/api/v1/imports/properties",
        headers=headers,
        files={"file": ("properties.csv", io.BytesIO(csv_content), "text/csv")},
    )
    assert imported.status_code == 200
    assert imported.json()["imported_rows"] == 1
    preview = client.post(
        "/api/v1/imports/properties?preview=true",
        headers=headers,
        files={"file": ("preview.csv", io.BytesIO(b"name,brand,city,surface_m2\nPreview only,BUSINESS,Lyon,50\n"), "text/csv")},
    )
    assert preview.status_code == 200
    assert preview.json()["preview"] is True
    assert preview.json()["imported_rows"] == 1
    assert not any(item["name"] == "Preview only" for item in client.get("/api/v1/properties", headers=headers).json())
    property_id = client.get("/api/v1/properties", headers=headers).json()[0]["id"]
    expense = client.post("/api/v1/expenses", headers=headers, json={
        "property_id": property_id, "category": "Energy", "amount": 40000,
        "currency": "EUR", "expense_date": "2026-02-01",
    })
    assert expense.status_code == 201
    expense_id = expense.json()["id"]
    assert client.get("/api/v1/expenses?category=Energy", headers=headers).status_code == 200
    assert client.patch(f"/api/v1/expenses/{expense_id}", headers=headers, json={
        "amount": 41000, "currency": "usd",
    }).status_code == 200
    assert client.delete(f"/api/v1/expenses/{expense_id}", headers=headers).status_code == 204
    imported_expenses = client.post(
        "/api/v1/imports/expenses",
        headers=headers,
        files={"file": (
            "expenses.csv",
            io.BytesIO(f"property_id,category,amount,currency\n{property_id},Energy,100,EUR".encode()),
            "text/csv",
        )},
    )
    assert imported_expenses.status_code == 200
    assert imported_expenses.json()["imported_rows"] == 1
    accounting_import = client.post(
        "/api/v1/imports/expenses",
        headers=headers,
        files={"file": (
            "accounting.csv",
            io.BytesIO(f"asset_id,account_name,total,posting_date,currency_code\n{property_id},Utilities,125,2026-03-15,EUR".encode()),
            "text/csv",
        )},
    )
    assert accounting_import.status_code == 200
    assert accounting_import.json()["imported_rows"] == 1
    from reportlab.pdfgen.canvas import Canvas
    pdf_content = io.BytesIO()
    pdf = Canvas(pdf_content)
    pdf.drawString(40, 800, "name,brand,city,surface_m2")
    pdf.drawString(40, 780, "PDF imported,BUSINESS,Nantes,70")
    pdf.save()
    pdf_import = client.post(
        "/api/v1/imports/properties",
        headers=headers,
        files={"file": ("properties.pdf", io.BytesIO(pdf_content.getvalue()), "application/pdf")},
    )
    assert pdf_import.status_code == 200
    assert pdf_import.json()["imported_rows"] == 1
    blank_pdf = io.BytesIO()
    Canvas(blank_pdf).save()
    ocr_import = client.post(
        "/api/v1/imports/properties",
        headers=headers,
        files={"file": ("scanned.pdf", io.BytesIO(blank_pdf.getvalue()), "application/pdf")},
    )
    assert ocr_import.status_code == 200
    assert ocr_import.json()["ocr_required"] is True
    invalid_pdf_import = client.post(
        "/api/v1/imports/properties",
        headers=headers,
        files={"file": ("broken.pdf", io.BytesIO(b"not a pdf"), "application/pdf")},
    )
    assert invalid_pdf_import.status_code == 400
    monkeypatch.setattr(settings, "max_import_size_bytes", 3)
    oversized_import = client.post(
        "/api/v1/imports/properties",
        headers=headers,
        files={"file": ("large.csv", io.BytesIO(b"name,brand\nabc,BUSINESS"), "text/csv")},
    )
    assert oversized_import.status_code == 413
    assert client.post("/api/v1/expenses", headers=headers, json={
        "property_id": property_id, "category": "Capital", "amount": 30000,
        "currency": "EUR", "expense_date": "2026-03-01",
    }).status_code == 201
    invalid_document = client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": ("fake.pdf", io.BytesIO(b"not a pdf"), "application/pdf")},
    )
    assert invalid_document.status_code == 415
    empty_document = client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": ("empty.txt", io.BytesIO(b""), "text/plain")},
    )
    assert empty_document.status_code == 422

    document = client.post(
        f"/api/v1/documents?property_id={property_id}",
        headers=headers,
        files={"file": ("note.txt", io.BytesIO(b"private note"), "text/plain")},
        data={"property_id": str(property_id), "retention_days": "1"},
    )
    assert document.status_code == 201
    document_id = document.json()["id"]
    assert client.get("/api/v1/documents", headers=headers).status_code == 200
    assert client.get(f"/api/v1/documents?property_id={property_id}&content_type=text/plain&include_expired=true", headers=headers).json()[0]["id"] == document_id
    assert client.get(f"/api/v1/documents/{document_id}/download", headers=headers).status_code == 200
    assert client.delete(f"/api/v1/documents/{document_id}", headers=headers).status_code == 204
    assert client.get(f"/api/v1/documents/{document_id}/download", headers=headers).status_code == 404
    assert client.get(f"/api/v1/organizations/{organization_id}/members", headers=headers).status_code == 200

    recommendations = client.get("/api/v1/recommendations?brand=BUSINESS", headers=headers)
    assert recommendations.status_code == 200
    if recommendations.json():
        recommendation_id = recommendations.json()[0]["id"]
        assert client.patch(f"/api/v1/recommendations/{recommendation_id}", headers=headers, json={
            "status": "under_review",
        }).status_code == 200
    property_item = client.get(f"/api/v1/properties/{property_id}", headers=headers)
    assert property_item.status_code == 200
    assert client.patch(f"/api/v1/properties/{property_id}", headers=headers, json={
        **property_item.json(), "name": "Updated property",
    }).status_code == 200
    assert client.delete(f"/api/v1/properties/{property_id}", headers=headers).status_code == 204


def test_organization_members_finance_exports_and_billing(client: TestClient, monkeypatch):
    _, organization, headers = _account(client, "admin-coverage@example.invalid")
    organization_id = organization["id"]
    _, _, second_headers = _account(client, "member-coverage@example.invalid")

    member = client.post(f"/api/v1/organizations/{organization_id}/members", headers=headers, json={
        "email": "member-coverage@example.invalid",
        "role": "collaborateur",
        "permissions": ["read:properties"],
    })
    assert member.status_code == 201
    member_id = member.json()["id"]
    assert client.get(f"/api/v1/organizations/{organization_id}/members", headers=second_headers).status_code == 200
    assert client.patch(f"/api/v1/organizations/{organization_id}/members/{member_id}", headers=headers, json={
        "role": "lecteur", "permissions": [],
    }).status_code == 200
    assert client.post(f"/api/v1/organizations/{organization_id}/members", headers=headers, json={
        "email": "missing@example.invalid", "role": "lecteur",
    }).status_code == 404
    assert client.delete(
        f"/api/v1/organizations/{organization_id}/members/{member_id}",
        headers=headers,
    ).status_code == 204
    site = client.post(f"/api/v1/organizations/{organization_id}/sites", headers=headers, json={
        "name": "Coverage site", "code": "COV", "site_type": "office",
    })
    assert site.status_code == 201
    site_id = site.json()["id"]
    assert client.get(f"/api/v1/sites/{site_id}", headers=headers).status_code == 200
    assert client.patch(f"/api/v1/organizations/{organization_id}/sites/{site_id}", headers=headers, json={
        "name": "Updated site", "code": "COV2", "site_type": "office",
    }).status_code == 200
    assert client.delete(f"/api/v1/organizations/{organization_id}/sites/{site_id}", headers=headers).status_code == 204
    assert client.get(f"/api/v1/sites/{site_id}", headers=headers).status_code == 404
    new_org = client.post("/api/v1/organizations", headers=headers, json={
        "name": "Second organization", "brand": "HOME",
    })
    assert new_org.status_code == 201
    assert len(client.get("/api/v1/organizations", headers=headers).json()) == 2

    category = client.post("/api/v1/finance/categories", headers=headers, json={"name": "Utilities"})
    assert category.status_code == 201
    assert client.get("/api/v1/finance/categories", headers=headers).status_code == 200
    assert client.get("/api/v1/finance/exchange-rates", headers=headers).status_code == 200
    assert client.post("/api/v1/finance/exchange-rates", headers=headers, json={
        "base_currency": "EUR", "quote_currency": "EUR", "rate": 1,
        "effective_date": "2026-01-01",
    }).status_code == 400
    property_response = client.post("/api/v1/properties", headers=headers, json={
        "name": "Exported property", "brand": "BUSINESS", "surface_m2": 50,
    })
    assert property_response.status_code == 201
    for extension in ("csv", "xlsx", "pdf"):
        exported = client.get(f"/api/v1/exports/properties.{extension}", headers=headers)
        assert exported.status_code == 200
    assert client.get("/api/v1/exports/unknown.csv", headers=headers).status_code == 404

    plans = client.get("/api/v1/billing/plans", headers=headers)
    assert plans.status_code == 200
    assert any(item["plan"] == "business-pro" and item["recommended"] for item in plans.json())
    entitlements = client.get("/api/v1/billing/entitlements", headers=headers)
    assert entitlements.status_code == 200
    assert entitlements.json()["brand"] == "BUSINESS"
    assert "max_properties" in entitlements.json()["limits"]
    assert client.patch("/api/v1/subscriptions/current", headers=headers, json={"plan": "home-plus"}).status_code == 400
    from app.config import settings
    monkeypatch.setattr(settings, "stripe_price_ids", "")
    monkeypatch.setattr(settings, "stripe_secret_key", "")
    assert client.post("/api/v1/billing/checkout", headers=headers, params={
        "price_id": "price_test", "success_url": "http://localhost/success",
        "cancel_url": "http://localhost/cancel",
    }).status_code == 503
    monkeypatch.setattr(settings, "stripe_webhook_secret", "")
    assert client.post("/api/v1/billing/webhook", content=b"{}").status_code == 503
    assert client.get("/api/v1/subscriptions/current", headers=headers).status_code == 200
    secret = "whsec_test"
    monkeypatch.setattr(settings, "stripe_webhook_secret", secret)
    monkeypatch.setattr(settings, "stripe_price_ids", "business-pro=price_test")
    event = json.dumps({
        "id": "evt_checkout_test",
        "type": "checkout.session.completed",
        "data": {"object": {
            "metadata": {"organization_id": str(organization_id)},
            "customer": "cus_test",
            "client_reference_id": str(organization_id),
            "items": {"data": [{"price": {"id": "price_test"}}]},
        }},
    }).encode()
    timestamp = str(int(time.time()))
    signature = hmac.new(secret.encode(), f"{timestamp}.".encode() + event, hashlib.sha256).hexdigest()
    assert client.post("/api/v1/billing/webhook", content=event, headers={
        "Stripe-Signature": f"t={timestamp},v1={signature}",
    }).status_code == 204
    failed_event = json.dumps({
        "id": "evt_failed_test",
        "type": "invoice.payment_failed",
        "data": {"object": {"metadata": {"organization_id": str(organization_id)}}},
    }).encode()
    failed_signature = hmac.new(
        secret.encode(), f"{timestamp}.".encode() + failed_event, hashlib.sha256
    ).hexdigest()
    assert client.post("/api/v1/billing/webhook", content=failed_event, headers={
        "Stripe-Signature": f"t={timestamp},v1={failed_signature}",
    }).status_code == 204
    assert client.post("/api/v1/billing/webhook", content=event, headers={
        "Stripe-Signature": f"t={timestamp},v1={signature}",
    }).status_code == 204
    assert client.get("/api/v1/subscriptions/current", headers=headers).json()["status"] == "past_due"
    assert client.get("/api/v1/properties", headers={
        "Authorization": headers["Authorization"], "X-Organization-ID": "invalid",
    }).status_code == 400


def test_auth_lifecycle_and_dashboard_views(client: TestClient):
    token, organization, headers = _account(client, "auth-coverage@example.invalid")
    assert client.post("/api/v1/auth/register", json={
        "email": "auth-coverage@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "Duplicate", "brand": "BUSINESS",
    }).status_code == 409
    assert client.post("/api/v1/auth/login", json={
        "email": "auth-coverage@example.invalid", "password": "wrong",
    }).status_code == 401
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.get("/api/v1/auth/mfa", headers=headers).json()["enabled"] is False
    assert client.delete("/api/v1/auth/mfa", headers=headers).status_code == 200
    property_response = client.post("/api/v1/properties", headers=headers, json={
        "name": "Dashboard property", "brand": "BUSINESS", "surface_m2": 100,
        "occupant_count": 2, "status": "occupied",
    })
    property_id = property_response.json()["id"]
    assert client.post("/api/v1/expenses", headers=headers, json={
        "property_id": property_id, "category": "Energy", "amount": 100,
        "currency": "EUR", "expense_date": "2026-03-01",
    }).status_code == 201
    for path in (
        "/api/v1/dashboard/executive-report?brand=BUSINESS",
        "/api/v1/dashboard/energy?brand=BUSINESS",
        "/api/v1/dashboard/forecast?brand=BUSINESS&horizon_months=3",
        "/api/v1/dashboard/sites?brand=BUSINESS&start_date=2026-01-01&end_date=2026-12-31",
        "/api/v1/dashboard/summary?brand=BUSINESS&category=Energy&start_date=2026-01-01&end_date=2026-12-31",
    ):
        assert client.get(path, headers=headers).status_code == 200
    assert client.get("/api/v1/dashboard/summary?brand=UNKNOWN", headers=headers).status_code == 400
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_personal_data_export_and_erasure(client: TestClient):
    token, organization, headers = _account(client, "privacy@example.invalid")
    exported = client.get("/api/v1/auth/me/export", headers=headers)
    assert exported.status_code == 200
    assert exported.json()["profile"]["email"] == "privacy@example.invalid"
    assert exported.json()["memberships"][0]["organization_id"] == organization["id"]
    assert "password_hash" not in exported.text
    assert "access_token" not in exported.text
    erased = client.delete("/api/v1/auth/me", headers=headers)
    assert erased.status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": "privacy@example.invalid", "password": "Temporary-V1-Password!",
    }).status_code == 401
    assert client.post("/api/v1/auth/register", json={
        "email": "privacy@example.invalid",
        "password": "Temporary-V1-Password!",
        "organization_name": "Recreated account",
        "brand": "BUSINESS",
    }).status_code == 201


def test_comparators_benchmark_and_property_map(client: TestClient):
    _, organization, headers = _account(client, "comparators@example.invalid")
    property_response = client.post("/api/v1/properties", headers=headers, json={
        "name": "Comparator property", "brand": "HOME", "city": "Lyon", "surface_m2": 80,
    })
    property_id = property_response.json()["id"]
    assert client.post("/api/v1/expenses", headers=headers, json={
        "property_id": property_id, "category": "Energy", "amount": 800,
        "currency": "EUR", "expense_date": "2026-03-01",
    }).status_code == 201
    insurance = client.post("/api/v1/comparators/insurance", json=[
        {"provider": "A", "annual_premium": 500, "deductible": 200, "expected_claims": 0.5, "coverage_score": 80},
        {"provider": "B", "annual_premium": 450, "deductible": 100, "expected_claims": 0.5, "coverage_score": 75},
    ])
    assert insurance.status_code == 200
    assert insurance.json()[0]["provider"] == "B"
    energy = client.post("/api/v1/comparators/energy", json=[
        {"provider": "Green", "annual_cost": 900, "setup_cost": 100, "renewable_score": 90},
        {"provider": "Standard", "annual_cost": 850, "setup_cost": 0, "renewable_score": 30},
    ])
    assert energy.status_code == 200
    assert energy.json()[0]["provider"] == "Standard"
    benchmark = client.get("/api/v1/benchmarks/costs?brand=HOME", headers=headers)
    assert benchmark.status_code == 200
    assert benchmark.json()["available"] is False
    assert client.get("/api/v1/properties/map?brand=HOME", headers=headers).json()[0]["id"] == property_id


def test_site_scoped_membership_cannot_cross_site_data(client: TestClient):
    _, organization, admin_headers = _account(client, "site-admin@example.invalid")
    _, _, member_headers = _account(client, "site-member@example.invalid")
    organization_id = organization["id"]
    site_a = client.post(f"/api/v1/organizations/{organization_id}/sites", headers=admin_headers, json={
        "name": "Site A", "code": "A",
    }).json()["id"]
    site_b = client.post(f"/api/v1/organizations/{organization_id}/sites", headers=admin_headers, json={
        "name": "Site B", "code": "B",
    }).json()["id"]
    property_a = client.post("/api/v1/properties", headers=admin_headers, json={
        "name": "Scoped A", "brand": "BUSINESS", "site_id": site_a, "surface_m2": 10,
    }).json()["id"]
    property_b = client.post("/api/v1/properties", headers=admin_headers, json={
        "name": "Scoped B", "brand": "BUSINESS", "site_id": site_b, "surface_m2": 20,
    }).json()["id"]
    member = client.post(f"/api/v1/organizations/{organization_id}/members", headers=admin_headers, json={
        "email": "site-member@example.invalid", "role": "lecteur", "site_id": site_a,
    })
    assert member.status_code == 201
    scoped_headers = {
        **member_headers,
        "X-Organization-ID": str(organization_id),
    }
    assert [item["id"] for item in client.get("/api/v1/properties", headers=scoped_headers).json()] == [property_a]
    assert client.get(f"/api/v1/properties/{property_b}", headers=scoped_headers).status_code == 404
    assert client.post("/api/v1/expenses", headers=scoped_headers, json={
        "property_id": property_b, "category": "Blocked", "amount": 10, "currency": "EUR",
    }).status_code == 403


def test_site_scoped_agency_analytics_excludes_other_sites(client: TestClient):
    _, organization, admin_headers = _account(
        client, "analytics-site-admin@example.invalid", brand="AGENCY",
    )
    _, _, member_headers = _account(
        client, "analytics-site-member@example.invalid", brand="AGENCY",
    )
    organization_id = organization["id"]
    site_a = client.post(f"/api/v1/organizations/{organization_id}/sites", headers=admin_headers, json={
        "name": "Analytics Site A", "code": "AN-A",
    }).json()["id"]
    site_b = client.post(f"/api/v1/organizations/{organization_id}/sites", headers=admin_headers, json={
        "name": "Analytics Site B", "code": "AN-B",
    }).json()["id"]
    property_a = client.post("/api/v1/properties", headers=admin_headers, json={
        "name": "Analytics A", "brand": "AGENCY", "site_id": site_a,
    }).json()["id"]
    property_b = client.post("/api/v1/properties", headers=admin_headers, json={
        "name": "Analytics B", "brand": "AGENCY", "site_id": site_b,
    }).json()["id"]
    for property_id in (property_a, property_b):
        response = client.post("/api/v1/agency/opportunities", headers=admin_headers, json={
            "title": f"Opportunity {property_id}", "property_id": property_id,
            "stage": "lead", "amount": 1000,
        })
        assert response.status_code == 201
    member = client.post(f"/api/v1/organizations/{organization_id}/members", headers=admin_headers, json={
        "email": "analytics-site-member@example.invalid", "role": "lecteur", "site_id": site_a,
    })
    assert member.status_code == 201
    scoped_headers = {
        **member_headers,
        "X-Organization-ID": str(organization_id),
    }
    analytics = client.get("/api/v1/analytics/agency", headers=scoped_headers)
    assert analytics.status_code == 200
    assert analytics.json()["sales"]["opportunities"] == 1


def test_document_antivirus_is_required_in_production(client: TestClient, monkeypatch):
    from app.config import settings
    _, _, headers = _account(client, "antivirus@example.invalid")
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "antivirus_command", "")
    monkeypatch.setattr(settings, "supabase_url", "")
    monkeypatch.setattr(settings, "supabase_service_role_key", "")
    response = client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": ("note.txt", io.BytesIO(b"safe text"), "text/plain")},
    )
    assert response.status_code == 503


def test_scanned_pdf_uses_only_an_explicit_local_ocr_adapter(client: TestClient, monkeypatch):
    from app.config import settings
    from app import ocr

    _, _, headers = _account(client, "local-ocr@example.invalid")
    scanned_pdf = io.BytesIO()
    from reportlab.pdfgen.canvas import Canvas
    Canvas(scanned_pdf).save()
    calls: list[tuple[bytes, str]] = []

    def extract_text(content: bytes, filename: str) -> str:
        calls.append((content, filename))
        return "name,brand,city,surface_m2\nOCR property,BUSINESS,Lyon,90"

    monkeypatch.setattr(settings, "ocr_adapter", "local")
    monkeypatch.setattr(ocr, "_local_adapter", ocr.LocalOCRAdapter(extract_text))
    response = client.post(
        "/api/v1/imports/properties",
        headers=headers,
        files={"file": ("scanned.pdf", io.BytesIO(scanned_pdf.getvalue()), "application/pdf")},
    )

    assert response.status_code == 200
    assert response.json()["imported_rows"] == 1
    assert response.json()["ocr_required"] is False
    assert calls and calls[0][1] == "scanned.pdf"


def test_unapproved_ocr_configuration_does_not_execute_commands(monkeypatch):
    from app import ocr

    monkeypatch.setattr(ocr, "_local_adapter", ocr.LocalOCRAdapter(lambda *_: "unexpected"))
    assert ocr.get_ocr_adapter("tesseract --psm 6") is None
