#!/usr/bin/env python3
"""Measure representative IMMO-PILOT API endpoint latency."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path
import sys

import httpx

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def percentile(values: list[float], percentile_value: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((percentile_value / 100) * (len(ordered) - 1))))
    return ordered[index]


def summarize(samples: list[tuple[str, float, int]]) -> dict[str, object]:
    result: dict[str, object] = {"requests": len(samples), "endpoints": {}}
    for endpoint in sorted({item[0] for item in samples}):
        rows = [item for item in samples if item[0] == endpoint]
        latencies = [item[1] for item in rows]
        statuses: dict[str, int] = {}
        for _, _, status in rows:
            statuses[str(status)] = statuses.get(str(status), 0) + 1
        result["endpoints"][endpoint] = {
            "count": len(rows), "p50_ms": round(percentile(latencies, 50), 2),
            "p95_ms": round(percentile(latencies, 95), 2),
            "mean_ms": round(statistics.mean(latencies), 2),
            "statuses": statuses,
        }
    return result


def run(base_url: str, token: str, organization_id: int, iterations: int) -> dict[str, object]:
    headers = {"Authorization": f"Bearer {token}", "X-Organization-ID": str(organization_id)}
    endpoints = (
        "/health", "/api/v1/properties", "/api/v1/expenses", "/api/v1/contracts",
        "/api/v1/dashboard/summary", "/api/v1/agency/dashboard",
        "/api/v1/portals/staff/requests",
    )
    samples: list[tuple[str, float, int]] = []
    with httpx.Client(base_url=base_url.rstrip("/"), headers=headers, timeout=30) as client:
        for _ in range(iterations):
            for endpoint in endpoints:
                started = time.perf_counter()
                response = client.get(endpoint)
                elapsed_ms = (time.perf_counter() - started) * 1000
                samples.append((endpoint, elapsed_ms, response.status_code))
    return summarize(samples)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--token", required=True, help="token printed by seed_demo_data.py")
    parser.add_argument("--organization-id", required=True, type=int)
    parser.add_argument("--volume", choices=("small", "large"), default="small",
                        help="profil de charge (seed correspondant recommandé)")
    parser.add_argument("--iterations", type=int, default=None)
    args = parser.parse_args()
    iterations = args.iterations if args.iterations is not None else (10 if args.volume == "small" else 50)
    if iterations < 1:
        parser.error("--iterations must be positive")
    print(json.dumps(run(args.base_url, args.token, args.organization_id, iterations), indent=2))


if __name__ == "__main__":
    main()
