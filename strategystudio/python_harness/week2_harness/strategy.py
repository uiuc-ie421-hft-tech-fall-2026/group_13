"""Week 1 strategy callbacks adapted to the lightweight Python harness."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from enum import Enum

from .events import BookUpdateEvent, Side, TradeEvent
from .feed import ticks_to_price
from .order_book import PriceLevelBook, ns_to_iso_utc


NS_PER_MILLISECOND = 1_000_000


class StrategyMode(str, Enum):
    SYMMETRIC = "symmetric"
    IMBALANCE = "imbalance"
    FULL = "full"


@dataclass(frozen=True, slots=True)
class StrategyConfig:
    symbol: str = "AAPL"
    mode: StrategyMode = StrategyMode.FULL
    depth_levels: int = 5
    target_half_spread_ticks: int = 1
    base_order_size: int = 20
    inventory_limit: int = 100
    max_imbalance_shift_ticks: int = 1
    max_inventory_shift_ticks: int = 2
    requote_threshold_ticks: int = 1
    max_quote_age_ms: int = 500
    stale_data_cutoff_ms: int = 1_000
    max_venue_spread_ticks: int = 5
    session_loss_limit_dollars: Decimal = Decimal("25")
    trading_start_ns: int = 1_793_718_000_000_000_000  # 2026-11-03 15:00:00 UTC
    shutdown_start_ns: int = 1_793_721_570_000_000_000  # 2026-11-03 15:59:30 UTC
    session_end_ns: int = 1_793_721_600_000_000_000  # 2026-11-03 16:00:00 UTC

    @property
    def uses_imbalance(self) -> bool:
        return self.mode in {StrategyMode.IMBALANCE, StrategyMode.FULL}

    @property
    def uses_inventory(self) -> bool:
        return self.mode is StrategyMode.FULL


@dataclass(frozen=True, slots=True)
class QuoteIntent:
    """Desired quote state for an execution adapter to reconcile safely."""

    timestamp_ns: int
    action: str
    reason: str
    bid_price_ticks: int | None
    bid_size: int
    ask_price_ticks: int | None
    ask_size: int
    best_bid_ticks: int | None
    best_ask_ticks: int | None
    imbalance: float | None
    inventory: int
    flatten_side: str | None = None
    flatten_size: int = 0
    flatten_limit_price_ticks: int | None = None

    def as_dict(self) -> dict[str, object]:
        item = asdict(self)
        item["timestamp_utc"] = ns_to_iso_utc(self.timestamp_ns)
        item["bid_price"] = (
            ticks_to_price(self.bid_price_ticks) if self.bid_price_ticks is not None else None
        )
        item["ask_price"] = (
            ticks_to_price(self.ask_price_ticks) if self.ask_price_ticks is not None else None
        )
        item["best_bid"] = (
            ticks_to_price(self.best_bid_ticks) if self.best_bid_ticks is not None else None
        )
        item["best_ask"] = (
            ticks_to_price(self.best_ask_ticks) if self.best_ask_ticks is not None else None
        )
        item["flatten_limit_price"] = (
            ticks_to_price(self.flatten_limit_price_ticks)
            if self.flatten_limit_price_ticks is not None
            else None
        )
        return item


class Week1Strategy:
    """Event-driven strategy skeleton with quote and inventory logic implemented.

    The class produces desired quote intents. A production harness must translate an
    intent into cancel/ack/new-order actions and must call ``on_fill`` for simulated
    fills. This separation keeps the Week 1 rules independent of Asher's final order
    API while making both market-data callbacks runnable now.
    """

    def __init__(self, config: StrategyConfig | None = None) -> None:
        self.config = config or StrategyConfig()
        self.book = PriceLevelBook()
        self.inventory = 0
        self.realized_pnl = Decimal("0")
        self.unrealized_pnl = Decimal("0")
        self.current_quote: tuple[int | None, int, int | None, int] | None = None
        self.last_quote_ns: int | None = None
        self.last_trade: TradeEvent | None = None
        self.batch_invalid = False
        self.batch_open = False
        self.batch_timestamp_ns: int | None = None
        self.halt_reason: str | None = None
        self.flatten_requested_inventory: int | None = None
        self.seen_fill_ids: set[str] = set()
        self.stats: Counter[str] = Counter()

    @property
    def flatten_requested(self) -> bool:
        return self.flatten_requested_inventory is not None

    def on_book_update(self, event: BookUpdateEvent) -> list[QuoteIntent]:
        """Update price-level state and evaluate only at an IEX batch boundary."""

        self.stats["book_rows"] += 1
        if not self.batch_open:
            self.batch_timestamp_ns = event.timestamp_ns
        elif event.timestamp_ns != self.batch_timestamp_ns:
            self.batch_invalid = True
            self.stats["batch_timestamp_mismatch"] += 1
        expected_record = "Z" if event.size == 0 else "R"
        if event.record_type != expected_record:
            self.batch_invalid = True
            self.stats["invalid_record_type"] += 1
        if self.book.apply(event):
            self.stats["delete_missing_level"] += 1
        if not event.completes_batch:
            self.batch_open = True
            return []

        self.stats["book_batches"] += 1
        self.batch_open = False
        self.batch_timestamp_ns = None
        if self.batch_invalid:
            self.batch_invalid = False
            return self._cancel_if_active(event.timestamp_ns, "invalid_prl_batch")
        self.batch_invalid = False
        return self._reconcile(event.timestamp_ns, trigger="book_update")

    def on_trade(self, event: TradeEvent) -> list[QuoteIntent]:
        """Accept each trade event and enforce age/staleness controls."""

        self.stats["trades"] += 1
        self.stats["trade_volume"] += event.size
        self.last_trade = event
        if event.timestamp_ns < self.config.trading_start_ns:
            return []
        if self.batch_open:
            self.stats["trades_deferred_during_prl_batch"] += 1
            return []
        return self._reconcile(event.timestamp_ns, trigger="trade")

    def on_timer(self, timestamp_ns: int) -> list[QuoteIntent]:
        """Enforce quote age, data staleness, and shutdown without a market tick."""

        self.stats["timer_events"] += 1
        if self.batch_open:
            self.stats["timer_events_during_prl_batch"] += 1
            return self._cancel_if_active(timestamp_ns, "incomplete_prl_batch")
        return self._reconcile(timestamp_ns, trigger="timer")

    def next_timer_ns(self, after_ns: int) -> int | None:
        """Return the next required strategy clock event strictly after ``after_ns``."""

        candidates: list[int] = []
        if after_ns < self.config.shutdown_start_ns:
            candidates.append(self.config.shutdown_start_ns)
        if self.current_quote is not None:
            if self.last_quote_ns is not None:
                candidates.append(
                    self.last_quote_ns
                    + self.config.max_quote_age_ms * NS_PER_MILLISECOND
                )
            if self.book.last_update_ns is not None:
                candidates.append(
                    self.book.last_update_ns
                    + self.config.stale_data_cutoff_ms * NS_PER_MILLISECOND
                    + 1
                )
        future = [candidate for candidate in candidates if candidate > after_ns]
        return min(future) if future else None

    def on_fill(
        self,
        *,
        fill_id: str | int,
        side: Side,
        quantity: int,
        price_ticks: int,
        timestamp_ns: int,
    ) -> list[QuoteIntent]:
        """Integration hook for the final harness's simulated fill callback."""

        del price_ticks  # P&L belongs to the execution adapter until its cost model is agreed.
        normalized_fill_id = str(fill_id)
        if normalized_fill_id in self.seen_fill_ids:
            self.stats["duplicate_fills_ignored"] += 1
            return []
        if quantity <= 0:
            raise ValueError("fill quantity must be positive")
        self.seen_fill_ids.add(normalized_fill_id)
        self.inventory += quantity if side is Side.BID else -quantity
        self.stats["fills"] += 1
        self.stats["filled_shares"] += quantity
        if abs(self.inventory) > self.config.inventory_limit:
            self.stats["inventory_limit_breaches"] += 1
            self.halt_reason = "inventory_limit_breach"
            return self._cancel_if_active(timestamp_ns, "inventory_limit_breach")
        # A fill changes actual working quantity even when rounded desired prices do not
        # move. Force a fresh desired-state intent, but retain the cached quote until risk
        # gating has a chance to issue the required cancellation.
        return self._reconcile(timestamp_ns, trigger="fill", force_refresh=True)

    def on_flatten_rejected(self, *, timestamp_ns: int) -> list[QuoteIntent]:
        """Clear a rejected liquidation request and issue a fresh one if still needed."""

        self.stats["flatten_rejections"] += 1
        self.flatten_requested_inventory = None
        return self._shutdown(timestamp_ns, reason="flatten_rejected")

    def on_pnl(
        self, *, realized: Decimal, unrealized: Decimal, timestamp_ns: int
    ) -> list[QuoteIntent]:
        """Integration hook for the final harness's documented P&L model."""

        self.realized_pnl = realized
        self.unrealized_pnl = unrealized
        if realized + unrealized <= -self.config.session_loss_limit_dollars:
            self.stats["loss_limit_triggers"] += 1
            self.halt_reason = "session_loss_limit"
            return self._cancel_if_active(timestamp_ns, "session_loss_limit")
        return []

    def finish(self, timestamp_ns: int | None = None) -> list[QuoteIntent]:
        """Cancel desired quotes and request liquidation of residual inventory."""

        end_ns = timestamp_ns or self.config.session_end_ns
        if self.batch_open:
            self.stats["unfinished_prl_batch_at_finish"] += 1
        return self._shutdown(end_ns, reason="finish")

    def _reconcile(
        self, timestamp_ns: int, *, trigger: str, force_refresh: bool = False
    ) -> list[QuoteIntent]:
        if timestamp_ns < self.config.trading_start_ns:
            self.stats["pretrade_events"] += 1
            return []
        if timestamp_ns >= self.config.shutdown_start_ns:
            self.stats["shutdown_events"] += 1
            return self._shutdown(timestamp_ns, reason="shutdown_window")
        if self.halt_reason is not None:
            self.stats["halted_events"] += 1
            return self._cancel_if_active(timestamp_ns, self.halt_reason)

        if self.book.last_update_ns is None:
            return self._cancel_if_active(timestamp_ns, "book_unavailable")
        age_ns = timestamp_ns - self.book.last_update_ns
        if age_ns > self.config.stale_data_cutoff_ms * NS_PER_MILLISECOND:
            self.stats["stale_book_events"] += 1
            return self._cancel_if_active(timestamp_ns, "stale_book")

        snapshot = self.book.snapshot()
        if not snapshot.is_two_sided or snapshot.spread_ticks is None:
            self.stats["one_sided_book_events"] += 1
            return self._cancel_if_active(timestamp_ns, "one_sided_book")
        if snapshot.spread_ticks <= 0:
            self.stats["locked_or_crossed_events"] += 1
            return self._cancel_if_active(timestamp_ns, "locked_or_crossed_book")
        if snapshot.spread_ticks > self.config.max_venue_spread_ticks:
            self.stats["wide_spread_events"] += 1
            return self._cancel_if_active(timestamp_ns, "venue_spread_above_limit")

        bid_levels = self.book.top_levels(Side.BID, self.config.depth_levels)
        ask_levels = self.book.top_levels(Side.ASK, self.config.depth_levels)
        bid_depth = sum(size for _, size in bid_levels)
        ask_depth = sum(size for _, size in ask_levels)
        total_depth = bid_depth + ask_depth
        if total_depth <= 0:
            self.stats["zero_depth_events"] += 1
            return self._cancel_if_active(timestamp_ns, "zero_depth")

        imbalance = Decimal(bid_depth - ask_depth) / Decimal(total_depth)
        imbalance = max(Decimal("-1"), min(Decimal("1"), imbalance))
        signal_shift = (
            Decimal(self.config.max_imbalance_shift_ticks) * imbalance
            if self.config.uses_imbalance
            else Decimal("0")
        )
        inventory_shift = (
            Decimal(self.config.max_inventory_shift_ticks)
            * Decimal(self.inventory)
            / Decimal(self.config.inventory_limit)
            if self.config.uses_inventory
            else Decimal("0")
        )
        assert snapshot.best_bid_ticks is not None and snapshot.best_ask_ticks is not None
        mid_ticks = Decimal(snapshot.best_bid_ticks + snapshot.best_ask_ticks) / Decimal(2)
        fair_ticks = mid_ticks + signal_shift - inventory_shift
        raw_bid = int(
            (fair_ticks - self.config.target_half_spread_ticks).to_integral_value(
                rounding=ROUND_FLOOR
            )
        )
        raw_ask = int(
            (fair_ticks + self.config.target_half_spread_ticks).to_integral_value(
                rounding=ROUND_CEILING
            )
        )
        bid_price = min(raw_bid, snapshot.best_bid_ticks)
        ask_price = max(raw_ask, snapshot.best_ask_ticks)
        if bid_price >= ask_price:
            self.stats["invalid_desired_quote"] += 1
            return self._cancel_if_active(timestamp_ns, "invalid_desired_quote")

        bid_size = min(
            self.config.base_order_size,
            max(0, self.config.inventory_limit - self.inventory),
        )
        ask_size = min(
            self.config.base_order_size,
            max(0, self.config.inventory_limit + self.inventory),
        )
        desired = (
            bid_price if bid_size else None,
            bid_size,
            ask_price if ask_size else None,
            ask_size,
        )
        if bid_size == 0 and ask_size == 0:
            return self._cancel_if_active(timestamp_ns, "no_inventory_capacity")

        quote_age_ns = (
            timestamp_ns - self.last_quote_ns if self.last_quote_ns is not None else None
        )
        if force_refresh:
            changed = True
        elif self.current_quote is None:
            changed = True
        else:
            current_bid, current_bid_size, current_ask, current_ask_size = (
                self.current_quote
            )
            bid_presence_changed = (current_bid is None) != (desired[0] is None)
            ask_presence_changed = (current_ask is None) != (desired[2] is None)
            bid_price_changed = (
                current_bid is not None
                and desired[0] is not None
                and abs(desired[0] - current_bid) >= self.config.requote_threshold_ticks
            )
            ask_price_changed = (
                current_ask is not None
                and desired[2] is not None
                and abs(desired[2] - current_ask) >= self.config.requote_threshold_ticks
            )
            changed = (
                bid_presence_changed
                or ask_presence_changed
                or bid_price_changed
                or ask_price_changed
                or desired[1] != current_bid_size
                or desired[3] != current_ask_size
            )
        aged = (
            quote_age_ns is not None
            and quote_age_ns >= self.config.max_quote_age_ms * NS_PER_MILLISECOND
        )
        if not changed and not aged:
            self.stats["unchanged_quote_events"] += 1
            return []

        reason = "desired_quote_changed" if changed else "maximum_quote_age"
        if trigger == "fill":
            reason = "inventory_changed_after_fill"
        self.current_quote = desired
        self.last_quote_ns = timestamp_ns
        self.stats["quote_intents"] += 1
        if bid_size == 0 or ask_size == 0:
            self.stats["one_sided_quote_intents"] += 1
        return [
            QuoteIntent(
                timestamp_ns=timestamp_ns,
                action="QUOTE",
                reason=reason,
                bid_price_ticks=desired[0],
                bid_size=bid_size,
                ask_price_ticks=desired[2],
                ask_size=ask_size,
                best_bid_ticks=snapshot.best_bid_ticks,
                best_ask_ticks=snapshot.best_ask_ticks,
                imbalance=float(imbalance),
                inventory=self.inventory,
            )
        ]

    def _shutdown(self, timestamp_ns: int, *, reason: str) -> list[QuoteIntent]:
        intents = self._cancel_if_active(timestamp_ns, reason)
        if self.inventory == 0:
            self.flatten_requested_inventory = None
            return intents
        if self.flatten_requested_inventory == self.inventory:
            return intents

        snapshot = self.book.snapshot()
        if self.inventory > 0:
            flatten_side = "SELL"
            limit_price = snapshot.best_bid_ticks
        else:
            flatten_side = "BUY"
            limit_price = snapshot.best_ask_ticks
        if limit_price is None:
            self.stats["flatten_unavailable_no_opposite_quote"] += 1
            return intents

        self.flatten_requested_inventory = self.inventory
        self.stats["flatten_intents"] += 1
        intents.append(
            QuoteIntent(
                timestamp_ns=timestamp_ns,
                action="FLATTEN",
                reason="residual_inventory_at_shutdown",
                bid_price_ticks=None,
                bid_size=0,
                ask_price_ticks=None,
                ask_size=0,
                best_bid_ticks=snapshot.best_bid_ticks,
                best_ask_ticks=snapshot.best_ask_ticks,
                imbalance=None,
                inventory=self.inventory,
                flatten_side=flatten_side,
                flatten_size=abs(self.inventory),
                flatten_limit_price_ticks=limit_price,
            )
        )
        return intents

    def _cancel_if_active(self, timestamp_ns: int, reason: str) -> list[QuoteIntent]:
        if self.current_quote is None:
            self.stats[f"suppressed_{reason}"] += 1
            return []
        snapshot = self.book.snapshot()
        self.current_quote = None
        self.last_quote_ns = timestamp_ns
        self.stats["cancel_intents"] += 1
        self.stats[f"cancel_{reason}"] += 1
        return [
            QuoteIntent(
                timestamp_ns=timestamp_ns,
                action="CANCEL_ALL",
                reason=reason,
                bid_price_ticks=None,
                bid_size=0,
                ask_price_ticks=None,
                ask_size=0,
                best_bid_ticks=snapshot.best_bid_ticks,
                best_ask_ticks=snapshot.best_ask_ticks,
                imbalance=None,
                inventory=self.inventory,
            )
        ]

