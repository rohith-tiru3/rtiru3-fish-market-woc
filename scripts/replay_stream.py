#!/usr/bin/env python3
"""Replay the busy-Saturday order events as a live stream, for the Streaming module.

By default each event is printed to stdout as one JSON line, in event-time order,
sped up 60x (one hour of trading every minute). Pipe it into your producer:

    python3 scripts/replay_stream.py | your_kafka_producer
    python3 scripts/replay_stream.py --speed 600 --out /tmp/live_orders.jsonl
    python3 scripts/replay_stream.py --speed 0     # no waiting, emit everything at once
    python3 scripts/replay_stream.py --late-rate 0.05 --duplicate-rate 0.02

Real streams are messy, so you can ask for some events to arrive late (up to
--max-delay minutes after their event time) and some to be delivered twice. Their
event_time and event_id never change, so watermarks and deduplication can catch them.
Use --seed to get the same late and duplicate events every run.

Swap the `emit` function for a Kafka, Event Hubs, Kinesis or Pub/Sub client
to publish to a real topic. Only the Python standard library is used here.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVENTS = ROOT / "data" / "stream" / "order_events.jsonl"


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--speed",
        type=float,
        default=60.0,
        help="how many times faster than real time (0 = no delay)",
    )
    ap.add_argument(
        "--out", type=Path, help="append events to this file instead of stdout"
    )
    ap.add_argument("--limit", type=int, help="stop after this many events")
    ap.add_argument(
        "--late-rate",
        type=float,
        default=0.0,
        help="share of events (0 to 1) that arrive late, out of order",
    )
    ap.add_argument(
        "--max-delay",
        type=float,
        default=30.0,
        help="the most a late event is delayed, in minutes of event time (default 30)",
    )
    ap.add_argument(
        "--duplicate-rate",
        type=float,
        default=0.0,
        help="share of events (0 to 1) delivered a second time",
    )
    ap.add_argument("--seed", type=int, help="random seed, for repeatable runs")
    args = ap.parse_args()
    rng = random.Random(args.seed)

    with open(EVENTS, encoding="utf-8") as fh:
        events = [json.loads(line) for line in fh]
    if args.limit:
        events = events[: args.limit]

    # Work out when each event is delivered. On time means at its event_time.
    deliveries = []
    for n, event in enumerate(events):
        t = datetime.fromisoformat(event["event_time"])
        if rng.random() < args.late_rate:
            t += timedelta(minutes=rng.uniform(1, args.max_delay))
        deliveries.append((t, n, event))
        if rng.random() < args.duplicate_rate:
            again = t + timedelta(seconds=rng.uniform(1, 120))
            deliveries.append((again, n, event))
    deliveries.sort(key=lambda x: (x[0], x[1]))

    sink = open(args.out, "a", encoding="utf-8") if args.out else sys.stdout

    def emit(event: dict) -> None:
        sink.write(json.dumps(event) + "\n")
        sink.flush()

    previous = None
    for t, _, event in deliveries:
        if previous is not None and args.speed > 0:
            time.sleep(max(0.0, (t - previous).total_seconds() / args.speed))
        previous = t
        emit(event)

    if args.out:
        sink.close()


if __name__ == "__main__":
    main()
