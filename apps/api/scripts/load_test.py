#!/usr/bin/env python3
"""Run a controlled asynchronous load test against an isolated API."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from collections import Counter

import httpx


ENDPOINTS = (
    "/api/v1/properties",
    "/api/v1/expenses",
    "/api/v1/dashboard/summary",
    "/api/v1/documents",
    "/api/v1/audit-logs",
)


def percentile(values: list[float], ratio: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = min(len(ordered) - 1, round(ratio * (len(ordered) - 1)))
    return ordered[index]


async def run(
    base_url: str,
    token: str,
    organization_id: int,
    users: int,
    requests_per_second: float,
    duration: int,
) -> dict[str, object]:
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Organization-ID": str(organization_id),
    }
    interval = users / requests_per_second
    samples: list[tuple[str, float, int | str]] = []
    started = time.perf_counter()
    request_count = max(1, round(duration / interval))

    async def worker(worker_id: int) -> None:
        async with httpx.AsyncClient(base_url=base_url.rstrip("/"), headers=headers, timeout=10) as client:
            for request_number in range(request_count):
                target = started + (worker_id * interval / users) + request_number * interval
                delay = target - time.perf_counter()
                if delay > 0:
                    await asyncio.sleep(delay)
                endpoint = ENDPOINTS[(worker_id * request_count + request_number) % len(ENDPOINTS)]
                request_started = time.perf_counter()
                try:
                    response = await client.get(endpoint)
                    status: int | str = response.status_code
                except Exception as exc:  # noqa: BLE001 - report request failures as test data
                    status = f"error:{type(exc).__name__}"
                samples.append((endpoint, (time.perf_counter() - request_started) * 1000, status))

    await asyncio.gather(*(worker(worker_id) for worker_id in range(users)))
    elapsed = time.perf_counter() - started
    latencies = [sample[1] for sample in samples]
    return {
        "duration_s": round(elapsed, 2),
        "requests": len(samples),
        "target_rps": requests_per_second,
        "actual_rps": round(len(samples) / elapsed, 2),
        "p50_ms": round(percentile(latencies, 0.50), 2),
        "p95_ms": round(percentile(latencies, 0.95), 2),
        "p99_ms": round(percentile(latencies, 0.99), 2),
        "errors": sum(status != 200 for _, _, status in samples),
        "statuses": dict(Counter(str(status) for _, _, status in samples)),
        "endpoints": {
            endpoint: {
                "requests": sum(current == endpoint for current, _, _ in samples),
                "p95_ms": round(
                    percentile(
                        [latency for current, latency, _ in samples if current == endpoint],
                        0.95,
                    ),
                    2,
                ),
            }
            for endpoint in ENDPOINTS
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    parser.add_argument("--token", required=True, help="synthetic test token")
    parser.add_argument("--organization-id", required=True, type=int)
    parser.add_argument("--users", type=int, default=10)
    parser.add_argument("--rps", type=float, default=20)
    parser.add_argument("--duration", type=int, default=60)
    args = parser.parse_args()
    if args.users < 1 or args.rps <= 0 or args.duration < 1:
        parser.error("--users, --rps and --duration must be positive")
    print(json.dumps(asyncio.run(run(
        args.base_url,
        args.token,
        args.organization_id,
        args.users,
        args.rps,
        args.duration,
    )), indent=2))


if __name__ == "__main__":
    main()
