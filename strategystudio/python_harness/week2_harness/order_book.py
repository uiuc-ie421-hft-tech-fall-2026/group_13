"""Price-level book reconstruction and independent PRL validation."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean, median
from typing import Iterable

from .events import BookUpdateEvent, Side
from .feed import iter_book_updates, ticks_to_price


def ns_to_iso_utc(timestamp_ns: int | None) -> str | None:
    """Render Unix nanoseconds without losing the final three digits."""

    if timestamp_ns is None:
        return None
    seconds, nanoseconds = divmod(timestamp_ns, 1_000_000_000)
    base = datetime.fromtimestamp(seconds, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return f"{base}.{nanoseconds:09d}Z"


def _percentile(values: list[int], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * percentile
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    weight = index - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def _tick_stats(values: list[int]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "min_dollars": None, "median_dollars": None,
                "mean_dollars": None, "p95_dollars": None, "max_dollars": None}
    return {
        "count": len(values),
        "min_dollars": min(values) / 100,
        "median_dollars": median(values) / 100,
        "mean_dollars": fmean(values) / 100,
        "p95_dollars": _percentile(values, 0.95) / 100,
        "max_dollars": max(values) / 100,
    }


@dataclass(frozen=True, slots=True)
class BookSnapshot:
    best_bid_ticks: int | None
    best_ask_ticks: int | None
    bid_levels: int
    ask_levels: int

    @property
    def is_two_sided(self) -> bool:
        return self.best_bid_ticks is not None and self.best_ask_ticks is not None

    @property
    def spread_ticks(self) -> int | None:
        if not self.is_two_sided:
            return None
        assert self.best_bid_ticks is not None and self.best_ask_ticks is not None
        return self.best_ask_ticks - self.best_bid_ticks


class PriceLevelBook:
    """IEX price-level state using exact integer-cent prices."""

    def __init__(self) -> None:
        self.bids: dict[int, int] = {}
        self.asks: dict[int, int] = {}
        self.last_update_ns: int | None = None

    def levels(self, side: Side) -> dict[int, int]:
        return self.asks if side is Side.ASK else self.bids

    def apply(self, event: BookUpdateEvent) -> bool:
        """Apply a full level replacement; return True for deletion of an absent level."""

        levels = self.levels(event.side)
        deleted_missing = False
        if event.size == 0:
            deleted_missing = event.price_ticks not in levels
            levels.pop(event.price_ticks, None)
        else:
            levels[event.price_ticks] = event.size
        self.last_update_ns = event.timestamp_ns
        return deleted_missing

    def snapshot(self) -> BookSnapshot:
        return BookSnapshot(
            best_bid_ticks=max(self.bids) if self.bids else None,
            best_ask_ticks=min(self.asks) if self.asks else None,
            bid_levels=len(self.bids),
            ask_levels=len(self.asks),
        )

    def top_levels(self, side: Side, depth: int) -> list[tuple[int, int]]:
        prices = sorted(self.levels(side), reverse=side is Side.BID)[:depth]
        levels = self.levels(side)
        return [(price, levels[price]) for price in prices]

    def depth(self, side: Side, depth: int) -> int:
        return sum(size for _, size in self.top_levels(side, depth))

    def level_distance_ticks(self, side: Side, depth: int) -> int | None:
        top = self.top_levels(side, depth)
        if len(top) < depth:
            return None
        best = top[0][0]
        last = top[-1][0]
        return best - last if side is Side.BID else last - best


def _add_anomaly(
    anomalies: list[dict[str, object]],
    *,
    limit: int,
    kind: str,
    severity: str,
    event: BookUpdateEvent,
    detail: str,
    snapshot: BookSnapshot | None = None,
) -> None:
    if len(anomalies) >= limit:
        return
    item: dict[str, object] = {
        "type": kind,
        "severity": severity,
        "row_number": event.row_number,
        "message_id": event.message_id,
        "timestamp_ns": event.timestamp_ns,
        "timestamp_utc": ns_to_iso_utc(event.timestamp_ns),
        "detail": detail,
    }
    if snapshot is not None:
        item["best_bid"] = (
            ticks_to_price(snapshot.best_bid_ticks)
            if snapshot.best_bid_ticks is not None
            else None
        )
        item["best_ask"] = (
            ticks_to_price(snapshot.best_ask_ticks)
            if snapshot.best_ask_ticks is not None
            else None
        )
    anomalies.append(item)


def validate_book_updates(
    events: Iterable[BookUpdateEvent],
    *,
    source: str,
    symbol: str = "AAPL",
    window_start_ns: int | None = None,
    window_end_ns: int | None = None,
    anomaly_limit: int = 100,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    """Rebuild the book and check completed IEX PRL batches."""

    book = PriceLevelBook()
    anomalies: list[dict[str, object]] = []
    counts: Counter[str] = Counter()
    batch_sizes: Counter[int] = Counter()
    batch_rows = 0
    batch_timestamp_ns: int | None = None
    first_timestamp_ns: int | None = None
    last_timestamp_ns: int | None = None
    first_two_sided_ns: int | None = None
    last_two_sided_ns: int | None = None
    max_active_levels = 0
    full_spreads: list[int] = []
    window_spreads: list[int] = []
    bid_level5_distances: list[int] = []
    ask_level5_distances: list[int] = []

    for event in events:
        counts["rows"] += 1
        counts[f"side_{event.side.value.lower()}"] += 1
        counts[f"record_{event.record_type}"] += 1
        counts[f"flag_{event.flag}"] += 1
        if batch_rows == 0:
            batch_timestamp_ns = event.timestamp_ns
        elif event.timestamp_ns != batch_timestamp_ns:
            counts["batch_timestamp_mismatches"] += 1
            _add_anomaly(
                anomalies,
                limit=anomaly_limit,
                kind="batch_timestamp_mismatch",
                severity="error",
                event=event,
                detail=(
                    f"Open PRL batch began at {batch_timestamp_ns}, "
                    f"but this row has {event.timestamp_ns}"
                ),
            )
        batch_rows += 1
        first_timestamp_ns = event.timestamp_ns if first_timestamp_ns is None else first_timestamp_ns
        last_timestamp_ns = event.timestamp_ns

        expected_record = "Z" if event.size == 0 else "R"
        if event.record_type != expected_record:
            counts["record_type_mismatches"] += 1
            _add_anomaly(
                anomalies,
                limit=anomaly_limit,
                kind="record_type_mismatch",
                severity="error",
                event=event,
                detail=f"Size {event.size} requires Record Type {expected_record}",
            )

        deleted_missing = book.apply(event)
        if deleted_missing:
            counts["delete_missing_level"] += 1
            _add_anomaly(
                anomalies,
                limit=anomaly_limit,
                kind="delete_missing_level",
                severity="warning",
                event=event,
                detail=f"Deletion targeted absent {event.side.value} level {ticks_to_price(event.price_ticks)}",
            )

        applied_size = book.levels(event.side).get(event.price_ticks, 0)
        if applied_size != event.size:
            counts["reconciliation_failures"] += 1
            _add_anomaly(
                anomalies,
                limit=anomaly_limit,
                kind="level_reconciliation_failure",
                severity="error",
                event=event,
                detail=f"Applied size {applied_size} does not equal source size {event.size}",
            )

        max_active_levels = max(max_active_levels, len(book.bids) + len(book.asks))
        if not event.completes_batch:
            continue

        counts["logical_events"] += 1
        batch_sizes[batch_rows] += 1
        batch_rows = 0
        batch_timestamp_ns = None
        snapshot = book.snapshot()
        if not snapshot.is_two_sided:
            counts["one_sided_or_empty_event_states"] += 1
            continue

        counts["two_sided_event_states"] += 1
        first_two_sided_ns = (
            event.timestamp_ns if first_two_sided_ns is None else first_two_sided_ns
        )
        last_two_sided_ns = event.timestamp_ns
        assert snapshot.spread_ticks is not None
        full_spreads.append(snapshot.spread_ticks)
        if snapshot.spread_ticks == 0:
            counts["locked_event_states"] += 1
            _add_anomaly(
                anomalies,
                limit=anomaly_limit,
                kind="locked_book",
                severity="error",
                event=event,
                detail="Best bid equals best ask after a completed PRL batch",
                snapshot=snapshot,
            )
        elif snapshot.spread_ticks < 0:
            counts["crossed_event_states"] += 1
            _add_anomaly(
                anomalies,
                limit=anomaly_limit,
                kind="crossed_book",
                severity="error",
                event=event,
                detail="Best bid exceeds best ask after a completed PRL batch",
                snapshot=snapshot,
            )

        in_window = (
            (window_start_ns is None or event.timestamp_ns >= window_start_ns)
            and (window_end_ns is None or event.timestamp_ns < window_end_ns)
        )
        if in_window:
            counts["window_two_sided_event_states"] += 1
            window_spreads.append(snapshot.spread_ticks)
            bid_distance = book.level_distance_ticks(Side.BID, 5)
            ask_distance = book.level_distance_ticks(Side.ASK, 5)
            if bid_distance is not None:
                bid_level5_distances.append(bid_distance)
            if ask_distance is not None:
                ask_level5_distances.append(ask_distance)

    if batch_rows:
        counts["unfinished_batch_rows"] = batch_rows

    hard_errors = (
        counts["record_type_mismatches"]
        + counts["reconciliation_failures"]
        + counts["locked_event_states"]
        + counts["crossed_event_states"]
        + counts["batch_timestamp_mismatches"]
        + counts["unfinished_batch_rows"]
    )
    coverage_issues: list[str] = []
    if counts["rows"] == 0:
        coverage_issues.append("no matching PRL rows")
    if counts["logical_events"] == 0:
        coverage_issues.append("no completed PRL batches")
    if counts["two_sided_event_states"] == 0:
        coverage_issues.append("no completed two-sided book states")
    if (
        window_start_ns is not None
        and window_end_ns is not None
        and counts["window_two_sided_event_states"] == 0
    ):
        coverage_issues.append("no completed two-sided book states in the analysis window")
    status = "FAIL" if hard_errors else ("INCOMPLETE" if coverage_issues else "PASS")
    final_snapshot = book.snapshot()
    report: dict[str, object] = {
        "status": status,
        "acceptance_issues": coverage_issues,
        "source": str(Path(source).resolve()),
        "symbol": symbol,
        "replay_order": ["Raw Timestamp", "Message ID", "source row"],
        "batch_rule": "Apply every PRL row; validate/quote only when Flag=1.",
        "counts": dict(sorted(counts.items())),
        "batch_size_distribution": {
            str(size): count for size, count in sorted(batch_sizes.items())
        },
        "first_timestamp_ns": first_timestamp_ns,
        "first_timestamp_utc": ns_to_iso_utc(first_timestamp_ns),
        "last_timestamp_ns": last_timestamp_ns,
        "last_timestamp_utc": ns_to_iso_utc(last_timestamp_ns),
        "first_two_sided_utc": ns_to_iso_utc(first_two_sided_ns),
        "last_two_sided_utc": ns_to_iso_utc(last_two_sided_ns),
        "max_active_price_levels": max_active_levels,
        "full_day_spread": _tick_stats(full_spreads),
        "analysis_window": {
            "start_ns": window_start_ns,
            "start_utc": ns_to_iso_utc(window_start_ns),
            "end_ns": window_end_ns,
            "end_utc": ns_to_iso_utc(window_end_ns),
            "spread": _tick_stats(window_spreads),
            "bid_best_to_level5_distance": _tick_stats(bid_level5_distances),
            "ask_best_to_level5_distance": _tick_stats(ask_level5_distances),
        },
        "final_book": {
            "bid_levels": final_snapshot.bid_levels,
            "ask_levels": final_snapshot.ask_levels,
            "best_bid": (
                ticks_to_price(final_snapshot.best_bid_ticks)
                if final_snapshot.best_bid_ticks is not None
                else None
            ),
            "best_ask": (
                ticks_to_price(final_snapshot.best_ask_ticks)
                if final_snapshot.best_ask_ticks is not None
                else None
            ),
        },
        "hard_error_count": hard_errors,
        "warning_count": counts["delete_missing_level"],
        "anomalies_returned": len(anomalies),
        "anomaly_limit": anomaly_limit,
    }
    return report, anomalies


def validate_order_book_file(
    path: str | Path,
    *,
    symbol: str = "AAPL",
    window_start_ns: int | None = None,
    window_end_ns: int | None = None,
    anomaly_limit: int = 100,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    return validate_book_updates(
        iter_book_updates(path, symbol=symbol),
        source=str(path),
        symbol=symbol,
        window_start_ns=window_start_ns,
        window_end_ns=window_end_ns,
        anomaly_limit=anomaly_limit,
    )

