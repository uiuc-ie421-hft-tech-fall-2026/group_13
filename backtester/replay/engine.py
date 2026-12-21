"""Event-driven backtest engine.

Replays T/PRL events ordered by (Raw Timestamp, Message ID), gates quoting on
complete books (Flag=1), fires strategy timers, owns order state (one order per
side, cancel-ack before replace), simulates trade-through fills, flattens with
marketable limit orders, and keeps FIFO P&L. Fills always happen at an order's
limit price, never at the mid. Order prices: ticks. Trades and money: 1e-4 $.
"""
from __future__ import annotations
from collections import Counter, deque
from dataclasses import dataclass
from .config import Config
from ..order_book import OrderBook
from .strategy import Week1Strategy, Snapshot, Quote, CancelAll, Flatten

TICK_PX4 = 100


@dataclass
class Order:
    oid: int
    side: str            # "B" / "S"
    price: int           # ticks
    size: int            # remaining
    ts: int
    kind: str            # QUOTE / FLATTEN
    ack_at: int | None = None   # set once a cancel has been sent


class Engine:
    def __init__(self, trade_start_ns, trade_stop_ns, end_ns, cfg: Config = Config(),
                 strategy=None):
        self.start, self.stop, self.end, self.cfg = trade_start_ns, trade_stop_ns, end_ns, cfg
        self.strategy = strategy or Week1Strategy(cfg, trade_start_ns, trade_stop_ns)
        self.book = OrderBook()
        self.batch_open = False
        self.snap: Snapshot | None = None
        self.last_trade = None           # (ts, px4)
        self.mid2 = None                 # last valid mid, in half-ticks
        self.orders: dict[str, Order] = {}
        self.flattening = None           # reason, once a FLATTEN intent arrives
        self.inventory = 0
        self.cash = self.costs = self.realized = 0
        self.lots: deque = deque()       # FIFO [signed_qty, price_ticks]
        self.fills, self.history, self.log = [], [], []
        self.halt = None
        self.residual = None
        self.finished = False
        self.reasons: Counter = Counter()
        self._oid = 0
        self._last_hist = None
        self._clock = 0

    # ---- P&L ----
    def gross(self):
        mark = self.inventory * self.mid2 * TICK_PX4 // 2 if self.inventory else 0
        return self.cash + mark

    def net(self):
        return self.gross() - self.costs

    def _reference(self, ts):
        """(price_px4, source) for the loss-limit check."""
        s = self.snap
        narrow = (s is not None and s.two_sided and not s.crossed
                  and s.ask - s.bid <= self.cfg.mark_max_spread_ticks)
        if (not narrow and self.last_trade
                and ts - self.last_trade[0] <= self.cfg.mark_trade_max_age_ns):
            return self.last_trade[1], "trade"
        return self.mid2 * TICK_PX4 // 2, "mid"

    def _limit_pnl(self, ts):
        if self.cfg.pnl_basis == "realized_net":
            return self.realized - self.costs
        total = self.cash + self.inventory * self._reference(ts)[0]
        return total - self.costs if self.cfg.pnl_basis == "total_net" else total

    def _mark_due_ns(self, now):
        """Next time the loss check changes with no market event."""
        due = []
        c = self.strategy.confirm_due_ns()
        if c is not None:
            due.append(c)
        if self.inventory and self.mid2 is not None and self._reference(now)[1] == "trade":
            due.append(self.last_trade[0] + self.cfg.mark_trade_max_age_ns + 1)
        return min(due) if due else None

    def _mark(self, ts):
        """Report P&L (on_pnl) and record the inventory / P&L series."""
        if self.mid2 is None or ts < self.start:
            return
        self._record(ts)
        was, since = self.strategy.halted, self.strategy.breach_since
        lp = self._limit_pnl(ts)
        intents = self.strategy.on_pnl(ts, lp)
        if self.strategy.halted and not was:
            ref, src = self._reference(ts)
            self.halt = {"ts": ts, "limit_pnl": lp / 1e4, "mid_net_pnl": self.net() / 1e4,
                         "reference": ref / 1e4, "reference_source": src,
                         "breach_since": since if since is not None else ts, "inventory": self.inventory,
                         "spread_ticks": self.snap.ask - self.snap.bid
                         if self.snap and self.snap.two_sided else None}
            self._log(ts, "HALT", note=f"limit_pnl={lp / 1e4:.4f} inv={self.inventory}")
        self._execute(ts, intents)

    def _record(self, ts):
        row = (self.inventory, self.net(), self.realized - self.costs, self.mid2, self.gross(),
               self._limit_pnl(ts))
        if row != self._last_hist:
            self._last_hist = row
            self.history.append((ts,) + row)

    def _log(self, ts, event, o: Order | None = None, note=""):
        self.log.append((ts, event, o.oid if o else "", o.kind if o else "",
                         o.side if o else "", o.price if o else "", o.size if o else "", note))

    # ---- orders ----
    def _submit(self, ts, side, price, size, kind):
        assert side not in self.orders, "two orders on one side"
        self._oid += 1
        o = Order(self._oid, side, price, size, ts, kind)
        worst = self.inventory + (size if side == "B" else -size)
        if size <= 0 or abs(worst) > max(self.cfg.inventory_limit, abs(self.inventory)):
            self._log(ts, "REJECT", o, "position cap")
            if kind == "QUOTE":
                self.strategy.on_reject(side)
            return
        self.orders[side] = o
        self._log(ts, "SUBMIT", o)
        if kind == "QUOTE":
            self.strategy.on_order_working(side, ts)

    def _cancel(self, ts, side, reason):
        o = self.orders.get(side)
        if o is None or o.ack_at is not None:
            return
        o.ack_at = ts + self.cfg.cancel_ack_ns
        self._log(ts, "CANCEL", o, reason)
        if o.kind == "QUOTE":
            self.reasons[reason] += 1
            self.strategy.on_order_inactive(side)
        if self.cfg.cancel_ack_ns == 0:
            self._ack(ts, o)

    def _ack(self, ts, o):
        del self.orders[o.side]
        self._log(ts, "CANCEL_ACK", o)

    def _execute(self, ts, intents):
        for i in intents:
            if isinstance(i, CancelAll):
                for side in list(self.orders):
                    # A running flatten is never cancelled by a risk gate.
                    if self.orders[side].kind == "QUOTE":
                        self._cancel(ts, side, i.reason)
            elif isinstance(i, Flatten):
                self.flattening = i.reason
                self._log(ts, "FLATTEN", note=i.reason)
                self._work_flatten(ts)
            elif isinstance(i, Quote):
                if self.flattening:      # only reachable with halt_is_terminal=False
                    if self.inventory or self.orders:
                        continue
                    self.flattening = None
                for side, px, sz in (("B", i.bid_price, i.bid_size), ("S", i.ask_price, i.ask_size)):
                    self._reconcile(ts, side, px, sz, side in i.refresh)

    def _reconcile(self, ts, side, px, sz, refresh):
        o = self.orders.get(side)
        if o is not None:
            if px is not None and (o.price, o.size) == (px, sz) and not refresh:
                return
            reason = ("NO_QUOTE" if px is None else "PRICE" if o.price != px
                      else "SIZE" if o.size != sz else "AGE")
            self._cancel(ts, side, reason)
            if side in self.orders:      # waiting for the cancel ack
                return
        if px is not None:
            self._submit(ts, side, px, sz, "QUOTE")

    def _work_flatten(self, ts):
        """Send / re-price the flatten order. Only acts on a complete, valid book."""
        if not self.flattening or self.batch_open or ts >= self.end:
            return
        if self.inventory == 0 or not self.snap or not self.snap.two_sided or self.snap.crossed:
            return
        side, price = ("S", self.snap.bid) if self.inventory > 0 else ("B", self.snap.ask)
        o = self.orders.get(side)
        if o and o.kind == "FLATTEN" and o.price != price and self.cfg.flatten_reprice != "never":
            self._cancel(ts, side, "REPRICE")
        if not self.orders:              # everything cancelled and acked
            self._submit(ts, side, price, abs(self.inventory), "FLATTEN")

    # ---- fills ----
    def _match(self, ts, px4, volume):
        """Trade-through fills; returns True if anything filled."""
        filled = False
        for side in ("B", "S"):
            o = self.orders.get(side)
            if o is None or volume <= 0:
                continue
            lim = o.price * TICK_PX4
            if not (px4 <= lim if side == "B" else px4 >= lim):
                continue
            # Two live orders may sit on both sides; one print is never used twice.
            qty = min(o.size, volume)
            volume -= qty
            o.size -= qty
            if o.size == 0:
                del self.orders[side]
                if o.kind == "QUOTE" and o.ack_at is None:
                    self.strategy.on_order_inactive(side)
            self._book_fill(ts, o, qty, px4)
            filled = True
        return filled

    def _book_fill(self, ts, o, qty, px4):
        signed = qty if o.side == "B" else -qty
        self.cash -= signed * o.price * TICK_PX4
        self.costs += qty * self.cfg.cost_px4_per_share
        left = signed
        while left and self.lots and self.lots[0][0] * left < 0:
            lot = self.lots[0]
            n = min(abs(left), abs(lot[0]))
            s = 1 if lot[0] > 0 else -1
            self.realized += s * n * (o.price - lot[1]) * TICK_PX4
            lot[0] -= s * n
            left += s * n
            if lot[0] == 0:
                self.lots.popleft()
        if left:
            self.lots.append([left, o.price])
        self.inventory += signed
        fid = len(self.fills) + 1
        self.fills.append({"fill_id": fid, "ts": ts, "side": "BUY" if signed > 0 else "SELL",
                           "kind": o.kind, "price": o.price / 100, "qty": qty, "order_id": o.oid,
                           "trade_print": px4 / 1e4, "inventory_after": self.inventory,
                           "mid": self.mid2 / 200 if self.mid2 is not None else None})
        self._log(ts, "FILL", o, f"fill_id={fid} qty={qty}")
        self.strategy.on_fill(fid, signed)

    # ---- clock ----
    def advance(self, ts):
        """Fire acks and strategy timers due at or before ts (before events at ts)."""
        spins, last, clock = 0, None, self._clock
        while not self.finished:
            due = [o.ack_at for o in self.orders.values() if o.ack_at is not None]
            t = self.strategy.next_timer_ns()
            if t is not None:
                due.append(t)
            m = self._mark_due_ns(clock)
            if m is not None:
                due.append(m)
            due.append(self.end)
            now = min(due)
            if now > ts:
                self._clock = max(self._clock, ts)
                return
            now = max(now, clock)
            self._clock = clock = now
            spins = spins + 1 if now == last else 0
            last = now
            if spins > 100:
                raise RuntimeError(f"timer does not advance at {now}")
            if now >= self.end:
                self.finish()
                return
            acked = [o for o in self.orders.values() if o.ack_at is not None and o.ack_at <= now]
            for o in acked:
                self._ack(now, o)
            if acked:
                self._work_flatten(now)
                if not self.batch_open:
                    self._execute(now, self.strategy.on_cancel_ack(now))
            elif t is not None and t <= now:
                self._execute(now, self.strategy.on_timer(now, not self.batch_open))
            else:
                self._mark(now)

    # ---- events ----
    def on_prl(self, ts, is_ask, price_ticks, size, record_type, flag):
        self.advance(ts)
        if self.finished:
            return
        self.book.apply(is_ask, price_ticks, size, record_type)
        self.batch_open = flag != 1
        if self.batch_open:
            return
        if ts < self.start and self.start - ts > 5 * 10**9:
            return                       # building the book; warm-up starts at 09:59:55
        n = self.cfg.imbalance_depth
        self.snap = s = Snapshot(ts, self.book.best_bid(), self.book.best_ask(),
                                 self.book.depth(n, False), self.book.depth(n, True))
        if s.two_sided and not s.crossed:
            self.mid2 = s.bid + s.ask
        self._mark(ts)                   # loss limit first, then flatten / quote
        self._work_flatten(ts)
        self._execute(ts, self.strategy.on_book(s))

    def on_trade(self, ts, px4, size):
        self.advance(ts)
        if self.finished:
            return
        self.last_trade = (ts, px4)
        if ts < self.start:
            return
        self._match(ts, px4, size)
        self._mark(ts)                   # the print itself can move the reference price
        if not self.batch_open:
            self._execute(ts, self.strategy.on_trade(ts))
            self._work_flatten(ts)

    def finish(self):
        """11:00:00 ET: no more fills; mark and report any residual separately."""
        if self.finished:
            return
        for side in list(self.orders):
            o = self.orders.pop(side)
            self._log(self.end, "EXPIRE", o, "END")
        if self.inventory:
            self.residual = {"shares": self.inventory, "final_mid": self.mid2 / 200,
                             "marked_value": self.inventory * self.mid2 / 200}
            self._log(self.end, "RESIDUAL", note=str(self.residual))
        if self.mid2 is not None:
            self._record(self.end)
        self.finished = True
