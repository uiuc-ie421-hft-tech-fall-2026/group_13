"""Inventory-aware market-making strategy (Week 1 spec + backtest conventions).

Owns fair value, skew, quote price/size, risk gates and the HALTED state.
Emits intents (QUOTE / CANCEL_ALL / FLATTEN); the engine owns orders, fills,
costs and P&L. All arithmetic is exact integer arithmetic.
"""
from __future__ import annotations
from dataclasses import dataclass
from .config import Config

ACTIVE, HALTED, SHUTDOWN = "ACTIVE", "HALTED", "SHUTDOWN"


@dataclass(frozen=True)
class Snapshot:
    """Complete book at a Flag=1 boundary. Prices in ticks."""
    ts: int
    bid: int | None
    ask: int | None
    bid_depth: int
    ask_depth: int

    @property
    def two_sided(self):
        return self.bid is not None and self.ask is not None

    @property
    def crossed(self):  # locked counts as crossed
        return self.two_sided and self.bid >= self.ask


@dataclass(frozen=True)
class Quote:
    bid_price: int | None
    bid_size: int
    ask_price: int | None
    ask_size: int
    refresh: frozenset = frozenset()   # sides whose working order hit max age


@dataclass(frozen=True)
class CancelAll:
    reason: str


@dataclass(frozen=True)
class Flatten:
    reason: str


def desired_quote(s: Snapshot, q: int, cfg: Config) -> Quote:
    """Spec sections 4-7. fair = mid + imbalance*1 tick - 2 ticks*(q/100), exact.

    Sizes assume no other same-side order is live (the engine's cancel-ack rule).
    """
    total = s.bid_depth + s.ask_depth
    den = 2 * total * cfg.inventory_limit
    num = ((s.bid + s.ask) * total * cfg.inventory_limit
           + 2 * cfg.max_signal_ticks * (s.bid_depth - s.ask_depth) * cfg.inventory_limit
           - 2 * cfg.max_inventory_ticks * q * total)
    floor_fv, ceil_fv = num // den, -((-num) // den)
    bid = min(floor_fv - cfg.half_spread_ticks, s.bid)
    ask = max(ceil_fv + cfg.half_spread_ticks, s.ask)
    bid_size = min(cfg.base_size, max(0, cfg.inventory_limit - q))
    ask_size = min(cfg.base_size, max(0, cfg.inventory_limit + q))
    return Quote(bid if bid_size else None, bid_size, ask if ask_size else None, ask_size)


class Week1Strategy:
    def __init__(self, cfg: Config, start_ns: int, stop_ns: int):
        self.cfg, self.start_ns, self.stop_ns = cfg, start_ns, stop_ns
        self.state = ACTIVE
        self.breach_since: int | None = None
        self.halted = False              # loss limit hit (also possible after shutdown)
        self.q = 0
        self.snap: Snapshot | None = None
        self.working: dict[str, int] = {}   # side -> submit ts (cancel not yet sent)
        self.rejected: set[str] = set()
        self._seen_fills: set[int] = set()

    # ---- order updates from the engine ----
    def on_order_working(self, side, ts):
        self.working[side] = ts

    def on_order_inactive(self, side):
        """Filled, or a cancel has been sent."""
        self.working.pop(side, None)

    def on_reject(self, side):
        self.working.pop(side, None)
        self.rejected.add(side)          # no retry until the next book update

    def on_fill(self, fill_id, signed_qty):
        if fill_id in self._seen_fills:  # duplicate/late updates never count twice
            return
        self._seen_fills.add(fill_id)
        self.q += signed_qty

    def on_pnl(self, ts, pnl_px4):
        limit = self.cfg.loss_limit_px4
        if pnl_px4 > limit:
            self.breach_since = None
        elif not self.halted and self.breach_since is None:
            self.breach_since = ts
        if (not self.halted and self.breach_since is not None
                and ts - self.breach_since >= self.cfg.halt_confirm_ns):
            self.breach_since = None
            self.halted = True
            out = [CancelAll("LOSS_LIMIT")]
            if self.state == ACTIVE:     # shutdown already started its own flatten
                self.state = HALTED
                out.append(Flatten("LOSS_LIMIT"))
            return out
        if (self.state == HALTED and not self.cfg.halt_is_terminal
                and pnl_px4 > limit and self.q == 0):
            self.halted, self.state = False, ACTIVE
        return []

    def confirm_due_ns(self):
        """When a pending loss-limit breach is confirmed (engine then re-marks)."""
        return None if self.breach_since is None else self.breach_since + self.cfg.halt_confirm_ns

    # ---- market events ----
    def on_book(self, snap: Snapshot):
        self.snap = snap
        self.rejected.clear()
        return self._decide(snap.ts)

    def on_trade(self, ts):
        return self._decide(ts)

    def on_cancel_ack(self, ts):
        return self._decide(ts)

    def on_timer(self, ts, book_complete=True):
        if ts >= self.stop_ns and self.state != SHUTDOWN:
            was_halted, self.state = self.state == HALTED, SHUTDOWN
            # A loss-limit flatten still running simply continues.
            return [CancelAll("SHUTDOWN")] + ([] if was_halted else [Flatten("SHUTDOWN")])
        if not book_complete:            # cannot quote mid-batch; only pull old orders
            if self._aged(ts) or self._stale(ts):
                return [CancelAll("TIMER_MID_BATCH")]
            return []
        return self._decide(ts)

    def next_timer_ns(self):
        due = [] if self.state == SHUTDOWN else [self.stop_ns]
        due += [t + self.cfg.quote_age_ns for t in self.working.values()]
        if self.working and self.snap:
            due.append(self.snap.ts + self.cfg.stale_book_ns + 1)  # "exceeds" 1,000 ms
        return min(due) if due else None

    # ---- decision ----
    def _aged(self, ts):
        return frozenset(s for s, t in self.working.items() if ts - t >= self.cfg.quote_age_ns)

    def _stale(self, ts):
        return self.snap is None or ts - self.snap.ts > self.cfg.stale_book_ns

    def _gate(self, ts):
        s, cfg = self.snap, self.cfg
        if self._stale(ts):
            return "STALE_BOOK"
        if not s.two_sided or s.bid_depth + s.ask_depth == 0:
            return "EMPTY_BOOK"
        if s.crossed:
            return "CROSSED_BOOK"
        if s.ask - s.bid > cfg.max_spread_ticks:
            return "WIDE_SPREAD"
        if abs(self.q) > cfg.inventory_limit:
            return "INVENTORY_LIMIT"
        return None

    def _decide(self, ts):
        if self.state != ACTIVE or not (self.start_ns <= ts < self.stop_ns):
            return []
        reason = self._gate(ts)
        if reason:
            return [CancelAll(reason)]
        d = desired_quote(self.snap, self.q, self.cfg)
        bid, ask = (None if "B" in self.rejected else d.bid_price,
                    None if "S" in self.rejected else d.ask_price)
        return [Quote(bid, d.bid_size if bid is not None else 0,
                      ask, d.ask_size if ask is not None else 0, self._aged(ts))]
