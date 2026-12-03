"""End-to-end CSV replay for the Week 2 strategy callbacks."""

from __future__ import annotations

import csv
import json
import time
from dataclasses import asdict
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any

from .events import BookUpdateEvent, TradeEvent
from .feed import iter_book_updates, iter_trades, merge_event_streams, ticks_to_price
from .order_book import ns_to_iso_utc
from .strategy import QuoteIntent, StrategyConfig, Week1Strategy


QUOTE_FIELDS = [
    "timestamp_ns",
    "timestamp_utc",
    "action",
    "reason",
    "bid_price",
    "bid_size",
    "ask_price",
    "ask_size",
    "best_bid",
    "best_ask",
    "imbalance",
    "inventory",
    "flatten_side",
    "flatten_size",
    "flatten_limit_price",
]


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return str(value)
    return value


def write_json(path: str | Path, payload: dict[str, object]) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def run_replay(
    *,
    trades_path: str | Path,
    book_path: str | Path,
    config: StrategyConfig | None = None,
    quotes_output: str | Path | None = None,
) -> dict[str, object]:
    """Stream both files, call both handlers, and return an auditable summary."""

    cfg = config or StrategyConfig()
    strategy = Week1Strategy(cfg)
    started = time.perf_counter()
    counts = {
        "merged_events": 0,
        "trade_events": 0,
        "book_rows": 0,
        "timer_events": 0,
        "quote_intents": 0,
        "quote_actions": 0,
        "cancel_actions": 0,
        "flatten_actions": 0,
        "quote_invariant_errors": 0,
        "passive_price_violations": 0,
        "order_size_violations": 0,
    }
    first_event_ns: int | None = None
    last_event_ns: int | None = None
    clock_ns: int | None = None
    first_intent: dict[str, object] | None = None
    last_intent: dict[str, object] | None = None
    invariant_issues: list[dict[str, object]] = []
    quote_active = False
    last_active_intent_ns: int | None = None
    max_active_intent_gap_ns = 0

    quote_handle = None
    quote_writer = None
    if quotes_output is not None:
        quote_path = Path(quotes_output)
        quote_path.parent.mkdir(parents=True, exist_ok=True)
        quote_handle = quote_path.open("w", encoding="utf-8", newline="")
        quote_writer = csv.DictWriter(quote_handle, fieldnames=QUOTE_FIELDS)
        quote_writer.writeheader()

    def record(intents: list[QuoteIntent]) -> None:
        nonlocal first_intent, last_intent
        nonlocal quote_active, last_active_intent_ns, max_active_intent_gap_ns
        for intent in intents:
            issues: list[str] = []
            if quote_active and last_active_intent_ns is not None:
                max_active_intent_gap_ns = max(
                    max_active_intent_gap_ns,
                    intent.timestamp_ns - last_active_intent_ns,
                )
            if intent.action == "QUOTE":
                counts["quote_actions"] += 1
                if intent.bid_size < 0 or intent.bid_size > cfg.base_order_size:
                    issues.append("bid size outside configured range")
                    counts["order_size_violations"] += 1
                if intent.ask_size < 0 or intent.ask_size > cfg.base_order_size:
                    issues.append("ask size outside configured range")
                    counts["order_size_violations"] += 1
                bid_capacity = max(0, cfg.inventory_limit - intent.inventory)
                ask_capacity = max(0, cfg.inventory_limit + intent.inventory)
                if intent.bid_size > bid_capacity:
                    issues.append("bid size exceeds filled-inventory capacity")
                    counts["order_size_violations"] += 1
                if intent.ask_size > ask_capacity:
                    issues.append("ask size exceeds filled-inventory capacity")
                    counts["order_size_violations"] += 1
                if intent.bid_size and intent.bid_price_ticks is None:
                    issues.append("positive bid size without a bid price")
                if intent.ask_size and intent.ask_price_ticks is None:
                    issues.append("positive ask size without an ask price")
                if (
                    intent.bid_price_ticks is not None
                    and intent.best_bid_ticks is not None
                    and intent.bid_price_ticks > intent.best_bid_ticks
                ):
                    issues.append("bid intent crosses above the current best bid")
                    counts["passive_price_violations"] += 1
                if (
                    intent.ask_price_ticks is not None
                    and intent.best_ask_ticks is not None
                    and intent.ask_price_ticks < intent.best_ask_ticks
                ):
                    issues.append("ask intent crosses below the current best ask")
                    counts["passive_price_violations"] += 1
                if (
                    intent.bid_price_ticks is not None
                    and intent.ask_price_ticks is not None
                    and intent.bid_price_ticks >= intent.ask_price_ticks
                ):
                    issues.append("desired bid is not below desired ask")
                    counts["passive_price_violations"] += 1
                if abs(intent.inventory) > cfg.inventory_limit:
                    issues.append("quote emitted beyond the inventory limit")
                quote_active = True
                last_active_intent_ns = intent.timestamp_ns
            elif intent.action == "CANCEL_ALL":
                counts["cancel_actions"] += 1
                if intent.bid_size or intent.ask_size:
                    issues.append("cancel intent contains nonzero quote size")
                quote_active = False
                last_active_intent_ns = None
            elif intent.action == "FLATTEN":
                counts["flatten_actions"] += 1
                if intent.flatten_size != abs(intent.inventory) or intent.flatten_size <= 0:
                    issues.append("flatten size does not match residual inventory")
                expected_side = "SELL" if intent.inventory > 0 else "BUY"
                if intent.flatten_side != expected_side:
                    issues.append("flatten side would not reduce inventory")
                if intent.flatten_limit_price_ticks is None:
                    issues.append("flatten intent has no marketable limit price")
                quote_active = False
                last_active_intent_ns = None
            else:
                issues.append(f"unknown intent action {intent.action!r}")

            item = intent.as_dict()
            public_item = {field: item.get(field) for field in QUOTE_FIELDS}
            counts["quote_intents"] += 1
            if issues:
                counts["quote_invariant_errors"] += len(issues)
                invariant_issues.append(
                    {
                        "timestamp_ns": intent.timestamp_ns,
                        "action": intent.action,
                        "issues": issues,
                    }
                )
            first_intent = public_item if first_intent is None else first_intent
            last_intent = public_item
            if quote_writer is not None:
                quote_writer.writerow(public_item)

    def dispatch_timers(before_ns: int) -> None:
        nonlocal clock_ns
        while clock_ns is not None:
            timer_ns = strategy.next_timer_ns(clock_ns)
            if timer_ns is None or timer_ns >= before_ns or timer_ns >= cfg.session_end_ns:
                return
            counts["timer_events"] += 1
            record(strategy.on_timer(timer_ns))
            clock_ns = timer_ns

    try:
        streams = (
            iter_trades(trades_path, symbol=cfg.symbol),
            iter_book_updates(book_path, symbol=cfg.symbol),
        )
        for event in merge_event_streams(*streams):
            if event.timestamp_ns >= cfg.session_end_ns:
                break
            dispatch_timers(event.timestamp_ns)
            counts["merged_events"] += 1
            first_event_ns = event.timestamp_ns if first_event_ns is None else first_event_ns
            last_event_ns = event.timestamp_ns
            if isinstance(event, TradeEvent):
                counts["trade_events"] += 1
                record(strategy.on_trade(event))
            elif isinstance(event, BookUpdateEvent):
                counts["book_rows"] += 1
                record(strategy.on_book_update(event))
            clock_ns = event.timestamp_ns
        dispatch_timers(cfg.session_end_ns)
        record(strategy.finish(cfg.session_end_ns))
    finally:
        if quote_handle is not None:
            quote_handle.close()

    elapsed = time.perf_counter() - started
    snapshot = strategy.book.snapshot()
    config_dict = {key: _json_value(value) for key, value in asdict(cfg).items()}
    failure_issues: list[str] = []
    coverage_issues: list[str] = []
    if counts["merged_events"] == 0:
        coverage_issues.append("no matching market-data events")
    if counts["trade_events"] == 0:
        coverage_issues.append("on_trade received no events")
    if counts["book_rows"] == 0:
        coverage_issues.append("on_book_update received no events")
    if strategy.stats["book_batches"] == 0:
        coverage_issues.append("no completed PRL batches")
    if counts["quote_actions"] == 0:
        coverage_issues.append("strategy emitted no quote intent")
    if last_event_ns is None or last_event_ns < cfg.shutdown_start_ns:
        coverage_issues.append("source data did not cover the shutdown boundary")
    if counts["quote_invariant_errors"]:
        failure_issues.append("quote/flatten intent invariants failed")
    if max_active_intent_gap_ns > cfg.max_quote_age_ms * 1_000_000:
        failure_issues.append("active quote intent exceeded the maximum quote age")
    if strategy.batch_open:
        failure_issues.append("replay ended with an unfinished PRL batch")
    if abs(strategy.inventory) > cfg.inventory_limit:
        failure_issues.append("final inventory exceeds the configured limit")
    if strategy.inventory != 0:
        if strategy.flatten_requested:
            coverage_issues.append("flatten intent awaits execution-model fill confirmation")
        else:
            failure_issues.append("residual inventory has no flatten intent")
    status = "FAIL" if failure_issues else ("INCOMPLETE" if coverage_issues else "PASS")
    handlers_exercised = ["finish"]
    if counts["trade_events"]:
        handlers_exercised.insert(0, "on_trade")
    if counts["book_rows"]:
        handlers_exercised.insert(0, "on_book_update")
    if counts["timer_events"]:
        handlers_exercised.insert(-1, "on_timer")
    summary: dict[str, object] = {
        "status": status,
        "acceptance_issues": failure_issues + coverage_issues,
        "purpose": "Week 2 callback and data-path integration smoke test",
        "trade_source": str(Path(trades_path).resolve()),
        "book_source": str(Path(book_path).resolve()),
        "symbol": cfg.symbol,
        "handlers_exercised": handlers_exercised,
        "replay_order": ["Raw Timestamp", "Message ID", "source row"],
        "strategy_config": config_dict,
        "counts": counts,
        "strategy_stats": dict(sorted(strategy.stats.items())),
        "first_event_ns": first_event_ns,
        "first_event_utc": ns_to_iso_utc(first_event_ns),
        "last_event_ns": last_event_ns,
        "last_event_utc": ns_to_iso_utc(last_event_ns),
        "elapsed_seconds": elapsed,
        "events_per_second": counts["merged_events"] / elapsed if elapsed else None,
        "final_inventory": strategy.inventory,
        "final_book": {
            "bid_levels": snapshot.bid_levels,
            "ask_levels": snapshot.ask_levels,
            "best_bid": (
                ticks_to_price(snapshot.best_bid_ticks)
                if snapshot.best_bid_ticks is not None
                else None
            ),
            "best_ask": (
                ticks_to_price(snapshot.best_ask_ticks)
                if snapshot.best_ask_ticks is not None
                else None
            ),
        },
        "first_quote_intent": first_intent,
        "last_quote_intent": last_intent,
        "intent_invariant_issues": invariant_issues,
        "risk_checks": {
            "passive_price_violations": counts["passive_price_violations"],
            "order_size_violations": counts["order_size_violations"],
            "max_active_intent_gap_ms": max_active_intent_gap_ns / 1_000_000,
            "configured_max_quote_age_ms": cfg.max_quote_age_ms,
        },
        "execution_model": {
            "implemented": False,
            "note": (
                "Quote intents are generated, but fills/P&L are deliberately not invented. "
                "Asher's execution adapter must acknowledge cancels, simulate fills, and call "
                "on_fill/on_pnl."
            ),
            "unavailable_metrics": [
                "fills",
                "passive fill rate",
                "gross P&L",
                "cost-adjusted P&L",
                "realized spread",
                "markouts",
                "holding time",
            ],
        },
    }
    return summary

