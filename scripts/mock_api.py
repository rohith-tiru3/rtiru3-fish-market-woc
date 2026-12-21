#!/usr/bin/env python3
"""A tiny mock REST API for the Fish Market, so you can practise ingesting from an API.

Run it:
    python3 scripts/mock_api.py            # serves on http://localhost:8000
    python3 scripts/mock_api.py --port 9000
    python3 scripts/mock_api.py --as-of 2025-06-30    # pretend today is 30 June 2025 (see below)
    python3 scripts/mock_api.py --failure-rate 0.3    # fail 30% of calls, to see your retries working

Endpoints (all return JSON):
    GET /                                    -> this list of endpoints
    GET /health                              -> {"status": "ok"}
    GET /fish                                -> the fish catalogue
    GET /prices                              -> the full official price history
    GET /prices?date=2024-07-06              -> prices valid on that date
    GET /reviews?page=1&page_size=100        -> customer reviews, paginated
    GET /reviews?since=2025-06-01T00:00:00   -> reviews posted after a timestamp (incremental loads)
    GET /reviews?until=2025-06-30T23:59:59   -> reviews posted up to a timestamp

The data files are static, so on their own every run sees the same reviews. To practise
incremental loads, start the API with --as-of: it only serves reviews posted up to that
date. Run your pipeline, restart the API with a later --as-of, run it again, and only the
new reviews should arrive.

Only the Python standard library is used. To make your pipeline robust, the API
fails on purpose about 5% of the time with HTTP 503: add retries. Change the rate with
--failure-rate (0 to 1), or switch failures off with --no-failures.
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = json.loads(
    (ROOT / "data" / "reference" / "fish_catalogue.json").read_text()
)
PRICES = json.loads((ROOT / "data" / "reference" / "price_list.json").read_text())
REVIEWS = [
    json.loads(line)
    for line in (ROOT / "data" / "raw" / "customer_reviews.jsonl")
    .read_text()
    .splitlines()
    if line
]
FAILURE_RATE = 0.05
AS_OF: str | None = None  # "YYYY-MM-DD": hide reviews posted after this date


ENDPOINTS = {
    "/health": "status check",
    "/fish": "the fish catalogue",
    "/prices": "official price history; ?date=YYYY-MM-DD for prices valid on a day",
    "/reviews": "customer reviews; ?page, ?page_size (max 500), ?since, ?until",
}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body) -> None:
        payload = json.dumps(body, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:  # noqa: N802 (name required by BaseHTTPRequestHandler)
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}

        if url.path == "/":
            return self._send(200, {"endpoints": ENDPOINTS})
        if url.path == "/health":
            return self._send(200, {"status": "ok"})
        if random.random() < FAILURE_RATE:
            return self._send(
                503, {"error": "Service temporarily unavailable, please retry"}
            )

        if url.path == "/fish":
            return self._send(200, {"data": CATALOGUE})

        if url.path == "/prices":
            if "date" not in q:
                return self._send(200, {"data": PRICES})
            try:
                d = date.fromisoformat(q["date"])
            except ValueError:
                return self._send(400, {"error": "date must be YYYY-MM-DD"})
            valid = [
                p
                for p in PRICES
                if date.fromisoformat(p["valid_from"]) <= d
                and (p["valid_to"] is None or d <= date.fromisoformat(p["valid_to"]))
            ]
            return self._send(200, {"date": d.isoformat(), "data": valid})

        if url.path == "/reviews":
            rows = REVIEWS
            if AS_OF:
                rows = [r for r in rows if r["posted_at"][:10] <= AS_OF]
            if "since" in q:
                rows = [r for r in rows if r["posted_at"] > q["since"]]
            if "until" in q:
                rows = [r for r in rows if r["posted_at"] <= q["until"]]
            try:
                page = max(1, int(q.get("page", 1)))
                size = min(500, max(1, int(q.get("page_size", 100))))
            except ValueError:
                return self._send(400, {"error": "page and page_size must be integers"})
            start = (page - 1) * size
            chunk = rows[start : start + size]
            next_page = page + 1 if start + size < len(rows) else None
            return self._send(
                200,
                {
                    "page": page,
                    "page_size": size,
                    "total": len(rows),
                    "next_page": next_page,
                    "data": chunk,
                },
            )

        return self._send(404, {"error": f"Unknown path {url.path}"})

    def log_message(self, fmt: str, *args) -> None:
        print(f"[mock-api] {self.address_string()} {fmt % args}")


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument(
        "--no-failures", action="store_true", help="disable the random 503 responses"
    )
    ap.add_argument(
        "--failure-rate",
        type=float,
        default=0.05,
        help="share of calls that fail with HTTP 503 (0 to 1)",
    )
    ap.add_argument(
        "--as-of",
        type=date.fromisoformat,
        help="only serve reviews posted up to this date (YYYY-MM-DD)",
    )
    args = ap.parse_args()
    global FAILURE_RATE, AS_OF
    FAILURE_RATE = 0.0 if args.no_failures else min(1.0, max(0.0, args.failure_rate))
    AS_OF = args.as_of.isoformat() if args.as_of else None
    server = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    print(f"Fish Market mock API on http://localhost:{args.port} (Ctrl+C to stop)")
    print(
        f"  failure rate {FAILURE_RATE:.0%}"
        + (f", reviews up to {AS_OF}" if AS_OF else "")
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
