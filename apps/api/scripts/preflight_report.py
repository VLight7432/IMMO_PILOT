"""Run non-destructive preproduction checks against an IMMO-PILOT API."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass
from typing import Any

import httpx


@dataclass
class Check:
    name: str
    ready: bool
    status_code: int | None = None
    detail: str = ""


def _detail(response: httpx.Response) -> str:
    try:
        body: Any = response.json()
    except ValueError:
        body = response.text[:200]
    return json.dumps(body, ensure_ascii=False, sort_keys=True)[:500]


def _request(
    client: httpx.Client,
    checks: list[Check],
    name: str,
    method: str,
    path: str,
    expected_status: set[int],
    **kwargs: Any,
) -> httpx.Response | None:
    try:
        response = client.request(method, path, **kwargs)
    except httpx.HTTPError as error:
        checks.append(Check(name=name, ready=False, detail=str(error)))
        return None
    checks.append(
        Check(
            name=name,
            ready=response.status_code in expected_status,
            status_code=response.status_code,
            detail=_detail(response),
        )
    )
    return response


def run(args: argparse.Namespace) -> list[Check]:
    checks: list[Check] = []
    headers = {"Accept": "application/json"}
    token = os.getenv("PREFLIGHT_TOKEN", "").strip()
    organization_id = os.getenv("PREFLIGHT_ORGANIZATION_ID", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if organization_id:
        headers["X-Organization-ID"] = organization_id

    with httpx.Client(
        base_url=args.base_url.rstrip("/"),
        headers=headers,
        timeout=args.timeout,
        follow_redirects=True,
    ) as client:
        _request(client, checks, "health", "GET", "/health", {200})
        ready = _request(client, checks, "ready", "GET", "/ready", {200})
        if ready is not None and ready.status_code == 200:
            body = ready.json()
            if body.get("status") != "ready":
                checks[-1].ready = False
                checks[-1].detail = f"status={body.get('status')!r}"

        cors = _request(
            client,
            checks,
            "cors_preflight",
            "OPTIONS",
            "/api/v1/organizations",
            {200, 204},
            headers={
                "Origin": args.origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization,x-organization-id",
            },
        )
        if cors is not None:
            allowed_origin = cors.headers.get("access-control-allow-origin")
            if allowed_origin != args.origin:
                checks[-1].ready = False
                checks[-1].detail = (
                    f"access-control-allow-origin={allowed_origin!r}, expected={args.origin!r}"
                )

        webhook = _request(
            client,
            checks,
            "webhook_rejects_unsigned_request",
            "POST",
            "/api/v1/billing/webhook",
            {400} if args.require_stripe else {400, 503},
            content=b"{}",
        )
        if webhook is not None and args.require_stripe and webhook.status_code != 400:
            checks[-1].ready = False

        if token and organization_id:
            for name, path in (
                ("authenticated_organizations", "/api/v1/organizations"),
                ("authenticated_properties", "/api/v1/properties"),
                ("authenticated_dashboard", "/api/v1/dashboard/summary"),
            ):
                _request(client, checks, name, "GET", path, {200})
        elif token or organization_id:
            checks.append(
                Check(
                    name="authenticated_context",
                    ready=False,
                    detail="PREFLIGHT_TOKEN and PREFLIGHT_ORGANIZATION_ID must be provided together",
                )
            )
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url",
        default=os.getenv("PREFLIGHT_BASE_URL", "http://localhost:8000"),
        help="API base URL (or PREFLIGHT_BASE_URL)",
    )
    parser.add_argument(
        "--origin",
        default=os.getenv("PREFLIGHT_ORIGIN", "https://vlight7432.github.io"),
        help="Browser origin to verify in CORS (or PREFLIGHT_ORIGIN)",
    )
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument(
        "--require-stripe",
        action="store_true",
        help="Require the webhook endpoint to reject unsigned requests with HTTP 400",
    )
    args = parser.parse_args()
    checks = run(args)
    report = {
        "base_url": args.base_url.rstrip("/"),
        "checks": [asdict(check) for check in checks],
        "overall_ready": all(check.ready for check in checks),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["overall_ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
