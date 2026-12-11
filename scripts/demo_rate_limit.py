"""Demo script for EduSense per-minute API rate limiting (D4).

Sends consecutive GET requests against a target EduSense endpoint and prints
status codes along with X-RateLimit-* and Retry-After headers.

Usage:
    # Default (localhost, 30 consecutive requests):
    python scripts/demo_rate_limit.py --token "<ACCESS_TOKEN>"

    # Custom endpoint (e.g. heavy_io export with default 20/min threshold -> triggers 429 at req #21):
    python scripts/demo_rate_limit.py --url "http://localhost:8000/api/v1/question-banks/<BANK_ID>/export?format=pdf" --token "<ACCESS_TOKEN>" --count 30

    # Or using environment variables:
    EDUSENSE_API_URL=http://localhost:8000/api/v1/courses EDUSENSE_TOKEN="<ACCESS_TOKEN>" python scripts/demo_rate_limit.py
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections import Counter

import httpx


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Demo EduSense API rate limiting (HTTP 429 + headers).")
    parser.add_argument(
        "--url",
        default=os.environ.get("EDUSENSE_API_URL", "http://localhost:8000/api/v1/courses"),
        help="Target GET endpoint URL (default: http://localhost:8000/api/v1/courses).",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("EDUSENSE_TOKEN", ""),
        help="JWT Bearer access token (or set EDUSENSE_TOKEN env var).",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=int(os.environ.get("EDUSENSE_DEMO_COUNT", "30")),
        help="Number of consecutive GET requests to send (default: 30).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="Per-request timeout in seconds (default: 15.0).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    headers: dict[str, str] = {"Accept": "application/json"}
    if args.token:
        headers["Authorization"] = f"Bearer {args.token.strip()}"

    print(f"Target URL : {args.url}")
    print(f"Auth mode  : {'Bearer JWT' if args.token else 'Anonymous (IP)'}")
    print(f"Requests   : {args.count}")
    print("-" * 86)
    print(f"{'#':>3} | {'Status':>6} | {'Limit':>6} | {'Rem':>5} | {'Reset':>10} | {'Retry-After':>11} | {'Time(ms)':>8}")
    print("-" * 86)

    counts: Counter[int] = Counter()
    first_429_body: str | None = None

    with httpx.Client(timeout=args.timeout) as client:
        for i in range(1, args.count + 1):
            t0 = time.perf_counter()
            resp = client.get(args.url, headers=headers)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            counts[resp.status_code] += 1

            rl_limit = resp.headers.get("X-RateLimit-Limit", "-")
            rl_rem = resp.headers.get("X-RateLimit-Remaining", "-")
            rl_reset = resp.headers.get("X-RateLimit-Reset", "-")
            retry_after = resp.headers.get("Retry-After", "-")

            print(
                f"{i:>3} | {resp.status_code:>6} | {rl_limit:>6} | {rl_rem:>5} | "
                f"{rl_reset:>10} | {retry_after:>11} | {elapsed_ms:>8.1f}"
            )
            if resp.status_code == 429 and first_429_body is None:
                first_429_body = resp.text

    print("-" * 86)
    print("Summary:", dict(sorted(counts.items())))
    if first_429_body:
        print("First 429 body:", first_429_body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
