# IMMO-PILOT API route security review

Date: 2026-12-06

## Scope

The FastAPI application routes were inventoried and reviewed for authentication,
tenant isolation, role enforcement, destructive-operation safety, and payment
integrity. The application exposes 165 `/api/` routes.

## Findings and remediation

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟠 HIGH | `apps/api/app/routers/organizations.py` | 35-70 | Organization deletion omitted CRM, rental, banking, accounting, event, and child publication/signature records. This could cause PostgreSQL foreign-key failures or orphaned records on SQLite. **Fixed with ordered child-first cleanup.** | 9/10 |
| 2 | 🟡 MEDIUM | `apps/api/app/routers/billing.py` | 137-147 | Checkout accepted a price whenever Stripe configuration was partial, without restricting it to the current organization's brand. **Fixed by requiring configured prices and validating the brand catalog.** | 9/10 |
| 3 | 🟡 MEDIUM | `apps/api/app/routers/subscriptions.py` | 42-43 | Administrators could activate a plan directly without payment confirmation. **Fixed by disabling direct plan mutation in production; Stripe webhooks remain the production source of truth.** | 9/10 |
| 4 | ⚪ LOW | `apps/api/app/routers/comparators.py` | 19-37 | Insurance and energy calculators are intentionally public and stateless, but their request lists were previously unbounded. **Fixed with a 100-item request limit; public exposure remains intentional.** | 8/10 |

## Route coverage

- 163 routes require authentication, tenant context, or an explicit role.
- The only unauthenticated application routes are the two stateless comparator
  calculators.
- Public authentication, health, documentation, and Stripe webhook behavior
  was reviewed separately; the webhook requires a valid signature.
- Tenant-scoped queries consistently use `organization_id`; site-scoped
  resources use the shared site-scope helper.

## Verification

- `49 passed` API tests.
- All API modules compile successfully.
- Organization deletion is covered through the agency CRM pipeline regression
  test, including signatures, publications, lead enrollment, tasks, and
  linked property data.

This review does not certify production readiness. PostgreSQL, private document
storage, antivirus, backup restoration, provider credential rotation, and
operational security configuration remain deployment prerequisites.
