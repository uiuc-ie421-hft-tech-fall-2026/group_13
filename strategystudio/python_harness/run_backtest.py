"""CLI smoke-test runner for the Week 2 lightweight harness."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace

from week2_harness.runner import run_replay, write_json
from week2_harness.strategy import StrategyConfig, StrategyMode


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Replay parsed AAPL T/PRL CSV files into the Week 1 strategy callbacks."
    )
    parser.add_argument("--trades", required=True, help="Path to 20261103_trd.csv")
    parser.add_argument("--book", required=True, help="Path to 20261103_prl.csv")
    parser.add_argument("--summary", required=True, help="JSON replay summary output")
    parser.add_argument("--quotes-output", help="Optional CSV of quote/cancel intents")
    parser.add_argument(
        "--mode",
        choices=[mode.value for mode in StrategyMode],
        default=StrategyMode.FULL.value,
    )
    parser.add_argument("--depth", type=int, choices=[1, 3, 5, 10], default=5)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config = replace(
        StrategyConfig(), mode=StrategyMode(args.mode), depth_levels=args.depth
    )
    summary = run_replay(
        trades_path=args.trades,
        book_path=args.book,
        config=config,
        quotes_output=args.quotes_output,
    )
    write_json(args.summary, summary)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

