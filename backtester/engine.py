"""Event-driven backtest engine.

Replays a merged, time-ordered stream of trade (T) and price-level (PRL)
events. Maintains the order book, drives the strategy, simulates fills with a
trade-through model, and tracks inventory and P&L. Risk halts and a timed
shutdown/flatten follow Xinning's spec.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from order_book import OrderBook
from strategy import desired_quote

QUOTE_AGE_NS = 500_000_000      # 500 ms
STALE_DATA_NS = 1_000_000_000   # 1 s
LOSS_LIMIT = -25.0              # dollars


@dataclass
class Resting:
    price: float
    size: int
    ts: int


@dataclass
class Engine:
    trade_start_ns: int
    trade_stop_ns: int            # stop increasing exposure; flatten here
    end_ns: int
    inventory: int = 0
    cash: float = 0.0
    bid: Resting | None = None
    ask: Resting | None = None
    halted: bool = False
    last_book_update_ns: int = 0
    # metrics / history
    fills: list = field(default_factory=list)       # (ts, side, price, size)
    history: list = field(default_factory=list)      # (ts, inventory, pnl)
    book: OrderBook = field(default_factory=OrderBook)

    # ---- helpers ----
    def mark_pnl(self, mid: float | None) -> float:
        m = mid if mid is not None else 0.0
        return self.cash + self.inventory * m

    def _record(self, ts: int):
        mid = self.book.mid()
        self.history.append((ts, self.inventory, self.mark_pnl(mid), mid))

    def _cancel_quotes(self):
        self.bid = None
        self.ask = None

    # ---- fills (trade-through) ----
    def _apply_trade_fills(self, ts: int, price: float, size: int):
        # Resting bid is lifted when someone sells through it (trade price <= bid).
        if self.bid is not None and price <= self.bid.price:
            qty = min(self.bid.size, size)
            self.inventory += qty
            self.cash -= self.bid.price * qty
            self.fills.append((ts, "BUY", self.bid.price, qty))
            self.bid = None if qty >= self.bid.size else Resting(self.bid.price, self.bid.size - qty, self.bid.ts)
        # Resting ask is hit when someone buys through it (trade price >= ask).
        elif self.ask is not None and price >= self.ask.price:
            qty = min(self.ask.size, size)
            self.inventory -= qty
            self.cash += self.ask.price * qty
            self.fills.append((ts, "SELL", self.ask.price, qty))
            self.ask = None if qty >= self.ask.size else Resting(self.ask.price, self.ask.size - qty, self.ask.ts)

    # ---- quoting ----
    def _update_quotes(self, ts: int):
        if self.halted or ts < self.trade_start_ns or ts >= self.trade_stop_ns:
            self._cancel_quotes()
            return
        if ts - self.last_book_update_ns > STALE_DATA_NS:
            self._cancel_quotes()
            return
        if self.mark_pnl(self.book.mid()) <= LOSS_LIMIT:
            self.halted = True
            self._cancel_quotes()
            return

        working_buy = self.bid.size if self.bid else 0
        working_ask = self.ask.size if self.ask else 0
        q = desired_quote(self.book, self.inventory, working_buy, working_ask)

        self.bid = self._reconcile(self.bid, q.bid_price, q.bid_size, ts)
        self.ask = self._reconcile(self.ask, q.ask_price, q.ask_size, ts)

    @staticmethod
    def _reconcile(resting: Resting | None, price, size, ts) -> Resting | None:
        if price is None or size <= 0:
            return None
        if resting is None:
            return Resting(price, size, ts)
        stale = ts - resting.ts > QUOTE_AGE_NS
        if abs(price - resting.price) >= 0.01 - 1e-9 or size != resting.size or stale:
            return Resting(price, size, ts)
        return resting  # unchanged, keep age

    # ---- main step ----
    def on_prl(self, ts, is_ask, price, size, record_type):
        self.book.apply(is_ask, price, size, record_type)
        self.last_book_update_ns = ts
        if ts >= self.trade_start_ns:
            self._update_quotes(ts)
            self._record(ts)

    def on_trade(self, ts, price, size):
        if self.trade_start_ns <= ts < self.trade_stop_ns and not self.halted:
            self._apply_trade_fills(ts, price, size)
        self._update_quotes(ts)
        if ts >= self.trade_start_ns:
            self._record(ts)

    def flatten(self, ts):
        """Flatten residual inventory at the current mid (shutdown)."""
        self._cancel_quotes()
        mid = self.book.mid()
        if mid is not None and self.inventory != 0:
            self.cash += self.inventory * mid
            side = "SELL" if self.inventory > 0 else "BUY"
            self.fills.append((ts, side + "_FLATTEN", mid, abs(self.inventory)))
            self.inventory = 0
        self._record(ts)
