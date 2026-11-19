"""Standalone PRL order-book consistency validator."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from week2_harness.order_book import validate_order_book_file
from week2_harness.runner import write_json
from week2_harness.strategy import StrategyConfig


ANOMALY_FIELDS = [
    "type",
    "severity",
    "row_number",
    "message_id",
    "timestamp_ns",
    "timestamp_utc",
    "best_bid",
    "best_ask",
    "detail",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rebuild the AAPL price-level book and validate completed PRL batches."
    )
    parser.add_argument("--book", required=True, help="Path to 20261103_prl.csv")
    parser.add_argument("--output", required=True, help="JSON validation report output")
    parser.add_argument("--anomalies", help="Optional CSV with the first reported anomalies")
    parser.add_argument("--anomaly-limit", type=int, default=100)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config = StrategyConfig()
    report, anomalies = validate_order_book_file(
        args.book,
        symbol=config.symbol,
        window_start_ns=config.trading_start_ns,
        window_end_ns=config.session_end_ns,
        anomaly_limit=args.anomaly_limit,
    )
    write_json(args.output, report)
    if args.anomalies:
        destination = Path(args.anomalies)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=ANOMALY_FIELDS)
            writer.writeheader()
            for anomaly in anomalies:
                writer.writerow({field: anomaly.get(field) for field in ANOMALY_FIELDS})
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

