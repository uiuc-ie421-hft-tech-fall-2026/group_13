#!/usr/bin/env python3
"""Run the IE421 W3D AAPL replay and validate the reconstructed order book."""
from __future__ import annotations
import argparse
import csv
import hashlib
import shutil
from collections import Counter
import json
import sys
import zipfile
from pathlib import Path
from decimal import Decimal
from datetime import datetime, timezone

SOURCES = json.loads(r'''{"config.py":"\"\"\"All tunable numbers and the not-yet-confirmed rules, in one place.\n\nWeek 1 spec values are frozen. The \"CONFIRM WITH ASHER\" block was implied by\nOption A but not agreed in the pairing session.\nPrices are integer ticks ($0.01); money is integer 1e-4 dollars (\"px4\").\n\"\"\"\nfrom dataclasses import dataclass\n\n\n@dataclass(frozen=True)\nclass Config:\n    # --- Week 1 spec (frozen) ---\n    half_spread_ticks: int = 1\n    imbalance_depth: int = 5\n    max_signal_ticks: int = 1\n    max_inventory_ticks: int = 2\n    inventory_limit: int = 100\n    base_size: int = 20\n    max_spread_ticks: int = 5\n    quote_age_ns: int = 500_000_000\n    stale_book_ns: int = 1_000_000_000\n    loss_limit_px4: int = -250_000           # -$25.00\n\n    # --- CONFIRM WITH ASHER (defaults, not agreed) ---\n    halt_is_terminal: bool = True            # False: resume once flat and P&L > limit\n    pnl_basis: str = \"total_net\"             # total_net | total_gross | realized_net\n    flatten_reprice: str = \"book_boundary\"   # book_boundary | never\n\n    # --- loss-limit check (chosen by k; CONFIRM WITH ASHER) ---\n    # Reference price: mid if spread <= mark_max_spread_ticks, else the last trade,\n    # else (trade older than mark_trade_max_age_ns) the mid. Reported P&L stays mid-marked.\n    mark_max_spread_ticks: int = 5\n    mark_trade_max_age_ns: int = 30_000_000_000\n    halt_confirm_ns: int = 1_000_000_000     # breach must hold this long; 0 = immediate\n\n    # --- harness ---\n    cost_px4_per_share: int = 10             # $0.001/share (assumption, CONFIRM WITH ASHER)\n    cancel_ack_ns: int = 0                   # v1 fill model has no latency","strategy.py":"\"\"\"Inventory-aware market-making strategy (Week 1 spec + backtest conventions).\n\nOwns fair value, skew, quote price/size, risk gates and the HALTED state.\nEmits intents (QUOTE / CANCEL_ALL / FLATTEN); the engine owns orders, fills,\ncosts and P&L. All arithmetic is exact integer arithmetic.\n\"\"\"\nfrom __future__ import annotations\nfrom dataclasses import dataclass\nfrom config import Config\n\nACTIVE, HALTED, SHUTDOWN = \"ACTIVE\", \"HALTED\", \"SHUTDOWN\"\n\n\n@dataclass(frozen=True)\nclass Snapshot:\n    \"\"\"Complete book at a Flag=1 boundary. Prices in ticks.\"\"\"\n    ts: int\n    bid: int | None\n    ask: int | None\n    bid_depth: int\n    ask_depth: int\n\n    @property\n    def two_sided(self):\n        return self.bid is not None and self.ask is not None\n\n    @property\n    def crossed(self):  # locked counts as crossed\n        return self.two_sided and self.bid >= self.ask\n\n\n@dataclass(frozen=True)\nclass Quote:\n    bid_price: int | None\n    bid_size: int\n    ask_price: int | None\n    ask_size: int\n    refresh: frozenset = frozenset()   # sides whose working order hit max age\n\n\n@dataclass(frozen=True)\nclass CancelAll:\n    reason: str\n\n\n@dataclass(frozen=True)\nclass Flatten:\n    reason: str\n\n\ndef desired_quote(s: Snapshot, q: int, cfg: Config) -> Quote:\n    \"\"\"Spec sections 4-7. fair = mid + imbalance*1 tick - 2 ticks*(q/100), exact.\n\n    Sizes assume no other same-side order is live (the engine's cancel-ack rule).\n    \"\"\"\n    total = s.bid_depth + s.ask_depth\n    den = 2 * total * cfg.inventory_limit\n    num = ((s.bid + s.ask) * total * cfg.inventory_limit\n           + 2 * cfg.max_signal_ticks * (s.bid_depth - s.ask_depth) * cfg.inventory_limit\n           - 2 * cfg.max_inventory_ticks * q * total)\n    floor_fv, ceil_fv = num // den, -((-num) // den)\n    bid = min(floor_fv - cfg.half_spread_ticks, s.bid)\n    ask = max(ceil_fv + cfg.half_spread_ticks, s.ask)\n    bid_size = min(cfg.base_size, max(0, cfg.inventory_limit - q))\n    ask_size = min(cfg.base_size, max(0, cfg.inventory_limit + q))\n    return Quote(bid if bid_size else None, bid_size, ask if ask_size else None, ask_size)\n\n\nclass Week1Strategy:\n    def __init__(self, cfg: Config, start_ns: int, stop_ns: int):\n        self.cfg, self.start_ns, self.stop_ns = cfg, start_ns, stop_ns\n        self.state = ACTIVE\n        self.breach_since: int | None = None\n        self.halted = False              # loss limit hit (also possible after shutdown)\n        self.q = 0\n        self.snap: Snapshot | None = None\n        self.working: dict[str, int] = {}   # side -> submit ts (cancel not yet sent)\n        self.rejected: set[str] = set()\n        self._seen_fills: set[int] = set()\n\n    # ---- order updates from the engine ----\n    def on_order_working(self, side, ts):\n        self.working[side] = ts\n\n    def on_order_inactive(self, side):\n        \"\"\"Filled, or a cancel has been sent.\"\"\"\n        self.working.pop(side, None)\n\n    def on_reject(self, side):\n        self.working.pop(side, None)\n        self.rejected.add(side)          # no retry until the next book update\n\n    def on_fill(self, fill_id, signed_qty):\n        if fill_id in self._seen_fills:  # duplicate/late updates never count twice\n            return\n        self._seen_fills.add(fill_id)\n        self.q += signed_qty\n\n    def on_pnl(self, ts, pnl_px4):\n        limit = self.cfg.loss_limit_px4\n        if pnl_px4 > limit:\n            self.breach_since = None\n        elif not self.halted and self.breach_since is None:\n            self.breach_since = ts\n        if (not self.halted and self.breach_since is not None\n                and ts - self.breach_since >= self.cfg.halt_confirm_ns):\n            self.breach_since = None\n            self.halted = True\n            out = [CancelAll(\"LOSS_LIMIT\")]\n            if self.state == ACTIVE:     # shutdown already started its own flatten\n                self.state = HALTED\n                out.append(Flatten(\"LOSS_LIMIT\"))\n            return out\n        if (self.state == HALTED and not self.cfg.halt_is_terminal\n                and pnl_px4 > limit and self.q == 0):\n            self.halted, self.state = False, ACTIVE\n        return []\n\n    def confirm_due_ns(self):\n        \"\"\"When a pending loss-limit breach is confirmed (engine then re-marks).\"\"\"\n        return None if self.breach_since is None else self.breach_since + self.cfg.halt_confirm_ns\n\n    # ---- market events ----\n    def on_book(self, snap: Snapshot):\n        self.snap = snap\n        self.rejected.clear()\n        return self._decide(snap.ts)\n\n    def on_trade(self, ts):\n        return self._decide(ts)\n\n    def on_cancel_ack(self, ts):\n        return self._decide(ts)\n\n    def on_timer(self, ts, book_complete=True):\n        if ts >= self.stop_ns and self.state != SHUTDOWN:\n            was_halted, self.state = self.state == HALTED, SHUTDOWN\n            # A loss-limit flatten still running simply continues.\n            return [CancelAll(\"SHUTDOWN\")] + ([] if was_halted else [Flatten(\"SHUTDOWN\")])\n        if not book_complete:            # cannot quote mid-batch; only pull old orders\n            if self._aged(ts) or self._stale(ts):\n                return [CancelAll(\"TIMER_MID_BATCH\")]\n            return []\n        return self._decide(ts)\n\n    def next_timer_ns(self):\n        due = [] if self.state == SHUTDOWN else [self.stop_ns]\n        due += [t + self.cfg.quote_age_ns for t in self.working.values()]\n        if self.working and self.snap:\n            due.append(self.snap.ts + self.cfg.stale_book_ns + 1)  # \"exceeds\" 1,000 ms\n        return min(due) if due else None\n\n    # ---- decision ----\n    def _aged(self, ts):\n        return frozenset(s for s, t in self.working.items() if ts - t >= self.cfg.quote_age_ns)\n\n    def _stale(self, ts):\n        return self.snap is None or ts - self.snap.ts > self.cfg.stale_book_ns\n\n    def _gate(self, ts):\n        s, cfg = self.snap, self.cfg\n        if self._stale(ts):\n            return \"STALE_BOOK\"\n        if not s.two_sided or s.bid_depth + s.ask_depth == 0:\n            return \"EMPTY_BOOK\"\n        if s.crossed:\n            return \"CROSSED_BOOK\"\n        if s.ask - s.bid > cfg.max_spread_ticks:\n            return \"WIDE_SPREAD\"\n        if abs(self.q) > cfg.inventory_limit:\n            return \"INVENTORY_LIMIT\"\n        return None\n\n    def _decide(self, ts):\n        if self.state != ACTIVE or not (self.start_ns <= ts < self.stop_ns):\n            return []\n        reason = self._gate(ts)\n        if reason:\n            return [CancelAll(reason)]\n        d = desired_quote(self.snap, self.q, self.cfg)\n        bid, ask = (None if \"B\" in self.rejected else d.bid_price,\n                    None if \"S\" in self.rejected else d.ask_price)\n        return [Quote(bid, d.bid_size if bid is not None else 0,\n                      ask, d.ask_size if ask is not None else 0, self._aged(ts))]","engine.py":"\"\"\"Event-driven backtest engine.\n\nReplays T/PRL events ordered by (Raw Timestamp, Message ID), gates quoting on\ncomplete books (Flag=1), fires strategy timers, owns order state (one order per\nside, cancel-ack before replace), simulates trade-through fills, flattens with\nmarketable limit orders, and keeps FIFO P&L. Fills always happen at an order's\nlimit price, never at the mid. Order prices: ticks. Trades and money: 1e-4 $.\n\"\"\"\nfrom __future__ import annotations\nfrom collections import Counter, deque\nfrom dataclasses import dataclass\nfrom config import Config\nfrom order_book import OrderBook\nfrom strategy import Week1Strategy, Snapshot, Quote, CancelAll, Flatten\n\nTICK_PX4 = 100\n\n\n@dataclass\nclass Order:\n    oid: int\n    side: str            # \"B\" / \"S\"\n    price: int           # ticks\n    size: int            # remaining\n    ts: int\n    kind: str            # QUOTE / FLATTEN\n    ack_at: int | None = None   # set once a cancel has been sent\n\n\nclass Engine:\n    def __init__(self, trade_start_ns, trade_stop_ns, end_ns, cfg: Config = Config(),\n                 strategy=None):\n        self.start, self.stop, self.end, self.cfg = trade_start_ns, trade_stop_ns, end_ns, cfg\n        self.strategy = strategy or Week1Strategy(cfg, trade_start_ns, trade_stop_ns)\n        self.book = OrderBook()\n        self.batch_open = False\n        self.snap: Snapshot | None = None\n        self.last_trade = None           # (ts, px4)\n        self.mid2 = None                 # last valid mid, in half-ticks\n        self.orders: dict[str, Order] = {}\n        self.flattening = None           # reason, once a FLATTEN intent arrives\n        self.inventory = 0\n        self.cash = self.costs = self.realized = 0\n        self.lots: deque = deque()       # FIFO [signed_qty, price_ticks]\n        self.fills, self.history, self.log = [], [], []\n        self.halt = None\n        self.residual = None\n        self.finished = False\n        self.reasons: Counter = Counter()\n        self._oid = 0\n        self._last_hist = None\n        self._clock = 0\n\n    # ---- P&L ----\n    def gross(self):\n        mark = self.inventory * self.mid2 * TICK_PX4 // 2 if self.inventory else 0\n        return self.cash + mark\n\n    def net(self):\n        return self.gross() - self.costs\n\n    def _reference(self, ts):\n        \"\"\"(price_px4, source) for the loss-limit check.\"\"\"\n        s = self.snap\n        narrow = (s is not None and s.two_sided and not s.crossed\n                  and s.ask - s.bid <= self.cfg.mark_max_spread_ticks)\n        if (not narrow and self.last_trade\n                and ts - self.last_trade[0] <= self.cfg.mark_trade_max_age_ns):\n            return self.last_trade[1], \"trade\"\n        return self.mid2 * TICK_PX4 // 2, \"mid\"\n\n    def _limit_pnl(self, ts):\n        if self.cfg.pnl_basis == \"realized_net\":\n            return self.realized - self.costs\n        total = self.cash + self.inventory * self._reference(ts)[0]\n        return total - self.costs if self.cfg.pnl_basis == \"total_net\" else total\n\n    def _mark_due_ns(self, now):\n        \"\"\"Next time the loss check changes with no market event.\"\"\"\n        due = []\n        c = self.strategy.confirm_due_ns()\n        if c is not None:\n            due.append(c)\n        if self.inventory and self.mid2 is not None and self._reference(now)[1] == \"trade\":\n            due.append(self.last_trade[0] + self.cfg.mark_trade_max_age_ns + 1)\n        return min(due) if due else None\n\n    def _mark(self, ts):\n        \"\"\"Report P&L (on_pnl) and record the inventory / P&L series.\"\"\"\n        if self.mid2 is None or ts < self.start:\n            return\n        self._record(ts)\n        was, since = self.strategy.halted, self.strategy.breach_since\n        lp = self._limit_pnl(ts)\n        intents = self.strategy.on_pnl(ts, lp)\n        if self.strategy.halted and not was:\n            ref, src = self._reference(ts)\n            self.halt = {\"ts\": ts, \"limit_pnl\": lp / 1e4, \"mid_net_pnl\": self.net() / 1e4,\n                         \"reference\": ref / 1e4, \"reference_source\": src,\n                         \"breach_since\": since if since is not None else ts, \"inventory\": self.inventory,\n                         \"spread_ticks\": self.snap.ask - self.snap.bid\n                         if self.snap and self.snap.two_sided else None}\n            self._log(ts, \"HALT\", note=f\"limit_pnl={lp / 1e4:.4f} inv={self.inventory}\")\n        self._execute(ts, intents)\n\n    def _record(self, ts):\n        row = (self.inventory, self.net(), self.realized - self.costs, self.mid2, self.gross(),\n               self._limit_pnl(ts))\n        if row != self._last_hist:\n            self._last_hist = row\n            self.history.append((ts,) + row)\n\n    def _log(self, ts, event, o: Order | None = None, note=\"\"):\n        self.log.append((ts, event, o.oid if o else \"\", o.kind if o else \"\",\n                         o.side if o else \"\", o.price if o else \"\", o.size if o else \"\", note))\n\n    # ---- orders ----\n    def _submit(self, ts, side, price, size, kind):\n        assert side not in self.orders, \"two orders on one side\"\n        self._oid += 1\n        o = Order(self._oid, side, price, size, ts, kind)\n        worst = self.inventory + (size if side == \"B\" else -size)\n        if size <= 0 or abs(worst) > max(self.cfg.inventory_limit, abs(self.inventory)):\n            self._log(ts, \"REJECT\", o, \"position cap\")\n            if kind == \"QUOTE\":\n                self.strategy.on_reject(side)\n            return\n        self.orders[side] = o\n        self._log(ts, \"SUBMIT\", o)\n        if kind == \"QUOTE\":\n            self.strategy.on_order_working(side, ts)\n\n    def _cancel(self, ts, side, reason):\n        o = self.orders.get(side)\n        if o is None or o.ack_at is not None:\n            return\n        o.ack_at = ts + self.cfg.cancel_ack_ns\n        self._log(ts, \"CANCEL\", o, reason)\n        if o.kind == \"QUOTE\":\n            self.reasons[reason] += 1\n            self.strategy.on_order_inactive(side)\n        if self.cfg.cancel_ack_ns == 0:\n            self._ack(ts, o)\n\n    def _ack(self, ts, o):\n        del self.orders[o.side]\n        self._log(ts, \"CANCEL_ACK\", o)\n\n    def _execute(self, ts, intents):\n        for i in intents:\n            if isinstance(i, CancelAll):\n                for side in list(self.orders):\n                    # A running flatten is never cancelled by a risk gate.\n                    if self.orders[side].kind == \"QUOTE\":\n                        self._cancel(ts, side, i.reason)\n            elif isinstance(i, Flatten):\n                self.flattening = i.reason\n                self._log(ts, \"FLATTEN\", note=i.reason)\n                self._work_flatten(ts)\n            elif isinstance(i, Quote):\n                if self.flattening:      # only reachable with halt_is_terminal=False\n                    if self.inventory or self.orders:\n                        continue\n                    self.flattening = None\n                for side, px, sz in ((\"B\", i.bid_price, i.bid_size), (\"S\", i.ask_price, i.ask_size)):\n                    self._reconcile(ts, side, px, sz, side in i.refresh)\n\n    def _reconcile(self, ts, side, px, sz, refresh):\n        o = self.orders.get(side)\n        if o is not None:\n            if px is not None and (o.price, o.size) == (px, sz) and not refresh:\n                return\n            reason = (\"NO_QUOTE\" if px is None else \"PRICE\" if o.price != px\n                      else \"SIZE\" if o.size != sz else \"AGE\")\n            self._cancel(ts, side, reason)\n            if side in self.orders:      # waiting for the cancel ack\n                return\n        if px is not None:\n            self._submit(ts, side, px, sz, \"QUOTE\")\n\n    def _work_flatten(self, ts):\n        \"\"\"Send / re-price the flatten order. Only acts on a complete, valid book.\"\"\"\n        if not self.flattening or self.batch_open or ts >= self.end:\n            return\n        if self.inventory == 0 or not self.snap or not self.snap.two_sided or self.snap.crossed:\n            return\n        side, price = (\"S\", self.snap.bid) if self.inventory > 0 else (\"B\", self.snap.ask)\n        o = self.orders.get(side)\n        if o and o.kind == \"FLATTEN\" and o.price != price and self.cfg.flatten_reprice != \"never\":\n            self._cancel(ts, side, \"REPRICE\")\n        if not self.orders:              # everything cancelled and acked\n            self._submit(ts, side, price, abs(self.inventory), \"FLATTEN\")\n\n    # ---- fills ----\n    def _match(self, ts, px4, volume):\n        \"\"\"Trade-through fills; returns True if anything filled.\"\"\"\n        filled = False\n        for side in (\"B\", \"S\"):\n            o = self.orders.get(side)\n            if o is None or volume <= 0:\n                continue\n            lim = o.price * TICK_PX4\n            if not (px4 <= lim if side == \"B\" else px4 >= lim):\n                continue\n            # Two live orders may sit on both sides; one print is never used twice.\n            qty = min(o.size, volume)\n            volume -= qty\n            o.size -= qty\n            if o.size == 0:\n                del self.orders[side]\n                if o.kind == \"QUOTE\" and o.ack_at is None:\n                    self.strategy.on_order_inactive(side)\n            self._book_fill(ts, o, qty, px4)\n            filled = True\n        return filled\n\n    def _book_fill(self, ts, o, qty, px4):\n        signed = qty if o.side == \"B\" else -qty\n        self.cash -= signed * o.price * TICK_PX4\n        self.costs += qty * self.cfg.cost_px4_per_share\n        left = signed\n        while left and self.lots and self.lots[0][0] * left < 0:\n            lot = self.lots[0]\n            n = min(abs(left), abs(lot[0]))\n            s = 1 if lot[0] > 0 else -1\n            self.realized += s * n * (o.price - lot[1]) * TICK_PX4\n            lot[0] -= s * n\n            left += s * n\n            if lot[0] == 0:\n                self.lots.popleft()\n        if left:\n            self.lots.append([left, o.price])\n        self.inventory += signed\n        fid = len(self.fills) + 1\n        self.fills.append({\"fill_id\": fid, \"ts\": ts, \"side\": \"BUY\" if signed > 0 else \"SELL\",\n                           \"kind\": o.kind, \"price\": o.price / 100, \"qty\": qty, \"order_id\": o.oid,\n                           \"trade_print\": px4 / 1e4, \"inventory_after\": self.inventory,\n                           \"mid\": self.mid2 / 200 if self.mid2 is not None else None})\n        self._log(ts, \"FILL\", o, f\"fill_id={fid} qty={qty}\")\n        self.strategy.on_fill(fid, signed)\n\n    # ---- clock ----\n    def advance(self, ts):\n        \"\"\"Fire acks and strategy timers due at or before ts (before events at ts).\"\"\"\n        spins, last, clock = 0, None, self._clock\n        while not self.finished:\n            due = [o.ack_at for o in self.orders.values() if o.ack_at is not None]\n            t = self.strategy.next_timer_ns()\n            if t is not None:\n                due.append(t)\n            m = self._mark_due_ns(clock)\n            if m is not None:\n                due.append(m)\n            due.append(self.end)\n            now = min(due)\n            if now > ts:\n                self._clock = max(self._clock, ts)\n                return\n            now = max(now, clock)\n            self._clock = clock = now\n            spins = spins + 1 if now == last else 0\n            last = now\n            if spins > 100:\n                raise RuntimeError(f\"timer does not advance at {now}\")\n            if now >= self.end:\n                self.finish()\n                return\n            acked = [o for o in self.orders.values() if o.ack_at is not None and o.ack_at <= now]\n            for o in acked:\n                self._ack(now, o)\n            if acked:\n                self._work_flatten(now)\n                if not self.batch_open:\n                    self._execute(now, self.strategy.on_cancel_ack(now))\n            elif t is not None and t <= now:\n                self._execute(now, self.strategy.on_timer(now, not self.batch_open))\n            else:\n                self._mark(now)\n\n    # ---- events ----\n    def on_prl(self, ts, is_ask, price_ticks, size, record_type, flag):\n        self.advance(ts)\n        if self.finished:\n            return\n        self.book.apply(is_ask, price_ticks, size, record_type)\n        self.batch_open = flag != 1\n        if self.batch_open:\n            return\n        if ts < self.start and self.start - ts > 5 * 10**9:\n            return                       # building the book; warm-up starts at 09:59:55\n        n = self.cfg.imbalance_depth\n        self.snap = s = Snapshot(ts, self.book.best_bid(), self.book.best_ask(),\n                                 self.book.depth(n, False), self.book.depth(n, True))\n        if s.two_sided and not s.crossed:\n            self.mid2 = s.bid + s.ask\n        self._mark(ts)                   # loss limit first, then flatten / quote\n        self._work_flatten(ts)\n        self._execute(ts, self.strategy.on_book(s))\n\n    def on_trade(self, ts, px4, size):\n        self.advance(ts)\n        if self.finished:\n            return\n        self.last_trade = (ts, px4)\n        if ts < self.start:\n            return\n        self._match(ts, px4, size)\n        self._mark(ts)                   # the print itself can move the reference price\n        if not self.batch_open:\n            self._execute(ts, self.strategy.on_trade(ts))\n            self._work_flatten(ts)\n\n    def finish(self):\n        \"\"\"11:00:00 ET: no more fills; mark and report any residual separately.\"\"\"\n        if self.finished:\n            return\n        for side in list(self.orders):\n            o = self.orders.pop(side)\n            self._log(self.end, \"EXPIRE\", o, \"END\")\n        if self.inventory:\n            self.residual = {\"shares\": self.inventory, \"final_mid\": self.mid2 / 200,\n                             \"marked_value\": self.inventory * self.mid2 / 200}\n            self._log(self.end, \"RESIDUAL\", note=str(self.residual))\n        if self.mid2 is not None:\n            self._record(self.end)\n        self.finished = True","run.py":"\"\"\"Run the strategy on parsed IEX AAPL data; write fills, orders, inventory/P&L.\n\nUsage:\n    python backtester/run.py [TRD_CSV PRL_CSV [OUT_DIR]]\nWithout arguments, CSVs are looked up in $IEX_DATA_DIR\n(default ~/Documents/IEX_DATA/parsed/full).\n\"\"\"\nfrom __future__ import annotations\nimport csv, json, os, sys\nsys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\nfrom collections import Counter\nfrom datetime import datetime, timezone, timedelta\nfrom config import Config\nfrom engine import Engine\n\nHERE = os.path.dirname(os.path.abspath(__file__))\nET = timezone(timedelta(hours=-5))  # EST on 2026-11-03\nBASELINE_W2 = {\"pnl\": -135.30, \"fills\": 10, \"max_abs_inventory\": 40}\n\n\ndef et_ns(h, m, s=0):\n    return int(datetime(2026, 11, 3, h, m, s, tzinfo=ET).timestamp()) * 10**9\n\n\nTRADE_START, TRADE_STOP, END = et_ns(10, 0), et_ns(10, 59, 30), et_ns(11, 0)\n\n\ndef et_str(ns):\n    return datetime.fromtimestamp(ns // 10**9, ET).strftime(\"%H:%M:%S\") + f\".{ns % 10**9:09d}\"\n\n\ndef load_events(trd_csv, prl_csv, end=END):\n    \"\"\"Events ordered by (Raw Timestamp, Message ID), integer prices.\"\"\"\n    events = []\n    with open(prl_csv, newline=\"\") as f:\n        for r in csv.DictReader(f):\n            ts = int(r[\"Raw Timestamp\"])\n            if ts > end:\n                continue\n            px4 = round(float(r[\"Price\"]) * 10000)\n            if px4 % 100:\n                raise ValueError(f\"book price not on a cent: {r['Price']}\")\n            events.append((ts, int(r[\"Message ID\"]), \"PRL\", int(r[\"ASK\"]), px4 // 100,\n                           int(r[\"Size\"]), r[\"Record Type\"], int(r[\"Flag\"])))\n    with open(trd_csv, newline=\"\") as f:\n        for r in csv.DictReader(f):\n            ts = int(r[\"Raw Timestamp\"])\n            if ts <= end:\n                events.append((ts, int(r[\"Message ID\"]), \"T\", round(float(r[\"Price\"]) * 10000),\n                               int(r[\"Size\"])))\n    events.sort(key=lambda e: e[:2])\n    return events\n\n\ndef replay(events, cfg=Config()):\n    eng = Engine(TRADE_START, TRADE_STOP, END, cfg)\n    for e in events:\n        if e[2] == \"PRL\":\n            eng.on_prl(e[0], *e[3:])\n        else:\n            eng.on_trade(e[0], *e[3:])\n    eng.advance(END)\n    return eng\n\n\ndef summarize(eng):\n    quotes = [f for f in eng.fills if f[\"kind\"] == \"QUOTE\"]\n    flat = [f for f in eng.fills if f[\"kind\"] == \"FLATTEN\"]\n    inv = [0] + [f[\"inventory_after\"] for f in eng.fills]\n    ev = Counter((r[1], r[3]) for r in eng.log)\n    return {\n        \"gross_pnl\": eng.gross() / 1e4, \"costs\": eng.costs / 1e4, \"net_pnl\": eng.net() / 1e4,\n        \"realized_net_pnl\": (eng.realized - eng.costs) / 1e4,\n        \"min_net_pnl\": min((h[2] for h in eng.history), default=0) / 1e4,\n        \"fills\": len(eng.fills), \"quote_fills\": len(quotes), \"flatten_fills\": len(flat),\n        \"shares_bought\": sum(f[\"qty\"] for f in eng.fills if f[\"side\"] == \"BUY\"),\n        \"shares_sold\": sum(f[\"qty\"] for f in eng.fills if f[\"side\"] == \"SELL\"),\n        \"max_long\": max(inv), \"max_short\": min(inv),\n        \"max_abs_inventory\": max(map(abs, inv)), \"final_inventory\": eng.inventory,\n        \"residual_inventory\": eng.residual,\n        \"halt\": None if not eng.halt else {**eng.halt, \"time_et\": et_str(eng.halt[\"ts\"]),\n                                             \"breach_since_et\": et_str(eng.halt[\"breach_since\"])},\n        \"flatten_done_et\": et_str(flat[-1][\"ts\"]) if flat and not eng.inventory else None,\n        \"quote_submits\": ev[\"SUBMIT\", \"QUOTE\"], \"quote_cancels\": ev[\"CANCEL\", \"QUOTE\"],\n        \"flatten_submits\": ev[\"SUBMIT\", \"FLATTEN\"],\n        \"rejects\": ev[\"REJECT\", \"QUOTE\"] + ev[\"REJECT\", \"FLATTEN\"],\n        \"quote_cancel_reasons\": dict(eng.reasons),\n    }\n\n\ndef write_outputs(eng, summary, out):\n    os.makedirs(out, exist_ok=True)\n\n    def dump(name, header, rows):\n        with open(os.path.join(out, name), \"w\", newline=\"\") as f:\n            w = csv.writer(f); w.writerow(header); w.writerows(rows)\n    keys = [\"fill_id\", \"ts\", \"side\", \"kind\", \"price\", \"qty\", \"order_id\", \"trade_print\",\n            \"inventory_after\", \"mid\"]\n    dump(\"fills.csv\", [\"time_et\"] + keys, [[et_str(f[\"ts\"])] + [f[k] for k in keys] for f in eng.fills])\n    dump(\"inventory_pnl.csv\", [\"time_et\", \"ts\", \"inventory\", \"net_pnl_mid\", \"gross_pnl_mid\",\n          \"realized_net_pnl\", \"loss_check_pnl\", \"mid\"],\n         [[et_str(t), t, i, p / 1e4, g / 1e4, r / 1e4, lp / 1e4, m / 200]\n          for t, i, p, r, m, g, lp in eng.history])\n    dump(\"orders.csv\", [\"time_et\", \"ts\", \"event\", \"order_id\", \"kind\", \"side\", \"price\", \"size\", \"note\"],\n         [[et_str(r[0]), *r[:5], r[5] / 100 if r[5] != \"\" else \"\", *r[6:]] for r in eng.log])\n    with open(os.path.join(out, \"summary.json\"), \"w\") as f:\n        json.dump(summary, f, indent=2)\n\n\ndef chart(eng, out_png, s):\n    import matplotlib\n    matplotlib.use(\"Agg\")\n    matplotlib.rcParams[\"axes.unicode_minus\"] = False\n    import matplotlib.pyplot as plt\n    mins = lambda ns: (ns - TRADE_START) / 6e10\n    x = [mins(h[0]) for h in eng.history]\n    fig, ax = plt.subplots(3, 1, figsize=(11, 9), sharex=True)\n    fig.suptitle(\"IEX AAPL 2026-11-03: Week 1 strategy under agreed conventions\")\n    ax[0].plot(x, [h[4] / 200 for h in eng.history], color=\"#555555\", lw=.8, label=\"IEX mid\")\n    for side, c, mk in ((\"BUY\", \"#2166ac\", \"^\"), (\"SELL\", \"#b2182b\", \"v\")):\n        for kind, edge in ((\"QUOTE\", \"none\"), (\"FLATTEN\", \"black\")):\n            f = [z for z in eng.fills if z[\"side\"] == side and z[\"kind\"] == kind]\n            if f:\n                ax[0].scatter([mins(z[\"ts\"]) for z in f], [z[\"price\"] for z in f], c=c, marker=mk,\n                              s=28, edgecolors=edge, zorder=3, label=f\"{side} {kind}\")\n    ax[0].set_ylabel(\"price ($)\"); ax[0].legend(fontsize=8)\n    ax[1].step(x, [h[1] for h in eng.history], where=\"post\", color=\"#2166ac\")\n    for y in (100, -100):\n        ax[1].axhline(y, color=\"grey\", ls=\":\")\n    ax[1].set_ylabel(\"inventory (shares)\")\n    ax[2].step(x, [h[2] / 1e4 for h in eng.history], where=\"post\", color=\"#542788\")\n    ax[2].axhline(-25, color=\"#b2182b\", ls=\":\", label=\"loss limit\")\n    ax[2].step(x, [h[6] / 1e4 for h in eng.history], where=\"post\", color=\"#e08214\", lw=.8,\n               label=\"P&L used by loss check\")\n    ax[2].set_ylabel(\"net P&L ($)\"); ax[2].set_xlabel(\"minutes after 10:00 ET\"); ax[2].legend(fontsize=8)\n    if eng.halt:\n        for a in ax:\n            a.axvline(mins(eng.halt[\"ts\"]), color=\"#b2182b\", ls=\"--\", lw=.8)\n    fig.tight_layout()\n    fig.savefig(out_png, dpi=130)\n    plt.close(fig)\n\n\nif __name__ == \"__main__\":\n    base = os.environ.get(\"IEX_DATA_DIR\", os.path.expanduser(\"~/Documents/IEX_DATA/parsed/full\"))\n    trd = sys.argv[1] if len(sys.argv) > 1 else os.path.join(base, \"20261103_trd.csv\")\n    prl = sys.argv[2] if len(sys.argv) > 2 else os.path.join(base, \"20261103_prl.csv\")\n    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, \"results\", \"w3\")\n    eng = replay(load_events(trd, prl))\n    s = summarize(eng)\n    write_outputs(eng, s, out)\n    print(json.dumps(s, indent=2))\n    print(\"W2 baseline:\", BASELINE_W2)\n    try:\n        chart(eng, os.path.join(out, \"backtest_AAPL_20261103.png\"), s)\n    except ImportError:\n        print(\"matplotlib not installed: chart skipped\")","order_book.py":"\"\"\"L2 order book reconstructed from IEX DEEP PRL events.\n\nEach PRL row updates one price level on one side:\n  - ASK column: 0 = bid, 1 = ask\n  - Record Type: 'R' = set this level to Size, 'Z' = remove this level (size 0)\n  - Flag: 0 = partial (more pieces of this atomic update coming), 1 = complete\n\nWe keep a price->size map per side. best_bid is the highest bid price with\nsize > 0; best_ask is the lowest ask price with size > 0.\n\"\"\"\nfrom __future__ import annotations\nfrom dataclasses import dataclass, field\n\n\n@dataclass\nclass OrderBook:\n    bids: dict[float, int] = field(default_factory=dict)  # price -> size\n    asks: dict[float, int] = field(default_factory=dict)\n\n    def apply(self, is_ask: int, price: float, size: int, record_type: str) -> None:\n        side = self.asks if is_ask else self.bids\n        if record_type == \"Z\" or size == 0:\n            side.pop(price, None)\n        else:  # 'R' set/replace\n            side[price] = size\n\n    def best_bid(self):\n        live = [p for p, s in self.bids.items() if s > 0]\n        return max(live) if live else None\n\n    def best_ask(self):\n        live = [p for p, s in self.asks.items() if s > 0]\n        return min(live) if live else None\n\n    def mid(self):\n        b, a = self.best_bid(), self.best_ask()\n        if b is None or a is None:\n            return None\n        return (b + a) / 2.0\n\n    def spread(self):\n        b, a = self.best_bid(), self.best_ask()\n        if b is None or a is None:\n            return None\n        return a - b\n\n    def is_crossed(self) -> bool:\n        b, a = self.best_bid(), self.best_ask()\n        return b is not None and a is not None and b >= a\n\n    def depth(self, n: int, is_ask: bool) -> int:\n        \"\"\"Total displayed size over the n nearest price levels on a side.\"\"\"\n        side = self.asks if is_ask else self.bids\n        live = sorted(((p, s) for p, s in side.items() if s > 0),\n                      key=lambda x: x[0], reverse=not is_ask)  # bids high->low, asks low->high\n        return sum(s for _, s in live[:n])"}''')


OVERLAY_SOURCE = r'''
from engine import Engine
from strategy import Week1Strategy, Snapshot, CancelAll, Flatten, ACTIVE, HALTED
from config import Config

class ProfitTargetStrategy(Week1Strategy):
    """Terminal profit exit; loss rules stay unchanged until profit exit."""
    def __init__(self, *args):
        super().__init__(*args)
        self.profit_taken = False

    def on_pnl(self, ts, pnl_px4):
        if self.profit_taken:
            return []
        return super().on_pnl(ts, pnl_px4)

class ProfitTargetEngine(Engine):
    def __init__(self, start_ns, stop_ns, end_ns, cfg, target_dollars=5):
        super().__init__(start_ns, stop_ns, end_ns, cfg,
                         strategy=ProfitTargetStrategy(cfg, start_ns, stop_ns))
        self.target_px4 = int(Decimal(str(target_dollars)) * 10000)
        if self.target_px4 <= 0:
            raise ValueError("Profit target must be positive")
        self.profit_stop = None

    def _mark(self, ts):
        # Original accounting and loss checks always run first.
        super()._mark(ts)
        s = self.snap
        if (self.strategy.state != ACTIVE or self.profit_stop is not None
                or ts < self.start or ts >= self.stop or self.batch_open
                or s is None or not s.two_sided or s.crossed
                or ts - s.ts > self.cfg.stale_book_ns):
            return
        opposite = s.bid if self.inventory > 0 else s.ask
        close_fee = abs(self.inventory) * self.cfg.cost_px4_per_share
        close_value = (self.cash + self.inventory * opposite * 100
                       - self.costs - close_fee)
        if close_value < self.target_px4:
            return
        self.profit_stop = {"ts": ts, "estimated_liquidation_net": close_value / 10000,
                            "target": self.target_px4 / 10000,
                            "inventory": self.inventory}
        self.strategy.profit_taken = True
        self.strategy.state = HALTED
        self.strategy.breach_since = None
        self._log(ts, "TAKE_PROFIT", note=json.dumps(self.profit_stop))
        self._execute(ts, [CancelAll("TAKE_PROFIT"), Flatten("TAKE_PROFIT")])

def check_engine(engine, cfg):
    signed_sum = 0
    cash = 0
    for fill in engine.fills:
        signed = fill["qty"] * (1 if fill["side"] == "BUY" else -1)
        signed_sum += signed
        cash -= signed * int(Decimal(str(fill["price"])) * 10000)
        assert signed_sum == fill["inventory_after"]
        assert abs(signed_sum) <= cfg.inventory_limit
    assert cash == engine.cash
    assert signed_sum == engine.inventory == engine.strategy.q
    assert engine.finished
    if engine.inventory:
        assert engine.residual and engine.residual["shares"] == engine.inventory
    else:
        assert engine.residual is None
    stop = getattr(engine, "profit_stop", None)
    if stop:
        exit_index = next(i for i, row in enumerate(engine.log) if row[1] == "TAKE_PROFIT")
        assert not any(row[1] == "SUBMIT" and row[3] == "QUOTE"
                       for row in engine.log[exit_index + 1:])
    return {"cash_px4": cash, "inventory": signed_sum,
            "ended_flat": engine.inventory == 0, "accounting": "PASS"}

def profit_unit_checks():
    def setup(cash, costs=0, batch=False, snap_time=0):
        e = ProfitTargetEngine(0, 100_000_000_000, 130_000_000_000, Config(), 5)
        e.snap = Snapshot(snap_time, 10000, 10002, 50, 50)
        e.mid2 = 20002
        e.cash, e.costs, e.batch_open = cash, costs, batch
        return e
    e = setup(50000); e._mark(1)
    assert e.profit_stop and not e.orders
    e = setup(50000, costs=1000); e._mark(1)
    assert e.profit_stop is None  # fees matter
    e = setup(60000, batch=True); e._mark(1)
    assert e.profit_stop is None  # no mid-batch exit decision
    e = setup(60000); e._mark(1_000_000_001)
    assert e.profit_stop is None  # stale book cannot trigger profit exit
    # Real partial flatten and repricing using the unchanged execution model.
    e = ProfitTargetEngine(0, 100_000_000_000, 130_000_000_000, Config(), 5)
    e.on_prl(0, 0, 10000, 50, "R", 0)
    e.on_prl(0, 1, 10002, 50, "R", 1)
    e.on_trade(1, 1000200, 20)
    assert e.inventory == -20
    e.on_prl(2, 0, 10000, 0, "Z", 0)
    e.on_prl(2, 1, 10002, 0, "Z", 0)
    e.on_prl(2, 0, 9968, 50, "R", 0)
    e.on_prl(2, 1, 9970, 50, "R", 1)
    assert e.profit_stop and e.orders["B"].kind == "FLATTEN"
    e.on_trade(3, 997000, 5)
    assert e.inventory == -15
    e.on_prl(4, 1, 9970, 0, "Z", 0)
    e.on_prl(4, 1, 9972, 50, "R", 1)
    assert e.orders["B"].price == 9972
    e.on_trade(5, 997200, 15)
    e.advance(130_000_000_000)
    check_engine(e, e.cfg)
    assert e.inventory == 0
    return "PASS: inclusive target, cost-aware target, mid-batch gating, stale gating, partial flatten and repricing"

def replay_engine(events, engine, end_ns):
    for event in events:
        if event[2] == "PRL":
            engine.on_prl(event[0], *event[3:])
        else:
            engine.on_trade(event[0], *event[3:])
    engine.advance(end_ns)
    return engine
'''

def sha256(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()

def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")

def price_ticks(value):
    scaled = Decimal(value) * 100
    if scaled != scaled.to_integral_value():
        raise ValueError("PRL price is not on a cent: " + value)
    if scaled <= 0:
        raise ValueError("PRL price is not positive: " + value)
    return int(scaled)

def audit_book(prl_path, OrderBook, out):
    counts = Counter()
    anomalies = []
    events = []
    ids = set()
    prior_key = None
    with prl_path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        needed = {"Raw Timestamp", "Message ID", "Tick Type", "Symbol", "ASK",
                  "Price", "Size", "Record Type", "Flag"}
        if not needed.issubset(reader.fieldnames or []):
            raise ValueError("PRL required columns are missing")
        for line, row in enumerate(reader, 2):
            counts["source_rows"] += 1
            try:
                if row["Symbol"].strip() != "AAPL" or row["Tick Type"].strip() != "PRL":
                    raise ValueError("Expected AAPL PRL rows only")
                ts, mid = int(row["Raw Timestamp"]), int(row["Message ID"])
                side, size, flag = int(row["ASK"]), int(row["Size"]), int(row["Flag"])
                record = row["Record Type"].strip()
                px = price_ticks(row["Price"])
                if side not in (0, 1) or flag not in (0, 1):
                    raise ValueError("Invalid ASK or Flag")
                if record not in ("R", "Z") or (record == "R" and size <= 0) or (record == "Z" and size != 0):
                    raise ValueError("Invalid record type / size")
                key = (ts, mid)
                if prior_key is not None and key < prior_key:
                    counts["source_order_inversions"] += 1
                prior_key = key
                if mid in ids:
                    raise ValueError("Duplicate PRL Message ID")
                ids.add(mid)
                events.append((ts, mid, line, side, px, size, record, flag))
            except (ValueError, KeyError, ArithmeticError) as error:
                counts["invalid_rows"] += 1
                anomalies.append({"line": line, "kind": "INVALID_ROW", "detail": str(error)})
    if not events:
        raise ValueError("No valid AAPL PRL events")
    events.sort(key=lambda item: item[:2])
    actual = OrderBook()
    reference = {0: {}, 1: {}}
    pending = False
    for ts, mid, line, side, px, size, record, flag in events:
        counts["applied_rows"] += 1
        counts["flag_" + str(flag) + "_rows"] += 1
        if record == "R":
            reference[side][px] = size
        else:
            if px not in reference[side]:
                counts["deletes_of_absent_levels"] += 1
                anomalies.append({"line": line, "kind": "DELETE_ABSENT", "detail": str((side, px))})
            reference[side].pop(px, None)
        actual.apply(side, px, size, record)
        # Compare every complete side map after every source operation.
        if actual.bids != reference[0] or actual.asks != reference[1]:
            counts["source_to_book_mismatches"] += 1
            anomalies.append({"line": line, "kind": "LEVEL_MISMATCH", "detail": "Current OrderBook differs from independent PRL state"})
        pending = flag == 0
        if pending:
            continue
        counts["complete_updates"] += 1
        expected_bid = max(reference[0], default=None)
        expected_ask = min(reference[1], default=None)
        if (actual.best_bid(), actual.best_ask()) != (expected_bid, expected_ask):
            counts["bbo_mismatches"] += 1
            anomalies.append({"line": line, "kind": "BBO_MISMATCH", "detail": str((expected_bid, expected_ask))})
        bid, ask = actual.best_bid(), actual.best_ask()
        if bid is not None and ask is not None:
            counts["two_sided_complete_updates"] += 1
            if bid == ask:
                counts["locked_complete_updates"] += 1
                anomalies.append({"line": line, "kind": "LOCKED", "detail": str(bid)})
            elif bid > ask:
                counts["crossed_complete_updates"] += 1
                anomalies.append({"line": line, "kind": "CROSSED", "detail": str((bid, ask))})
        for side_flag in (False, True):
            n = len(reference[int(side_flag)])
            expected_depth = sum(reference[int(side_flag)].values())
            if n and actual.depth(n, is_ask=side_flag) != expected_depth:
                counts["depth_mismatches"] += 1
                anomalies.append({"line": line, "kind": "DEPTH_MISMATCH", "detail": str(side_flag)})
    counts["unfinished_batches"] = int(pending)
    if pending:
        anomalies.append({"line": events[-1][2], "kind": "UNFINISHED_BATCH", "detail": "Final flag is 0"})
    required_zero = ("invalid_rows", "deletes_of_absent_levels", "source_to_book_mismatches",
                     "bbo_mismatches", "depth_mismatches", "locked_complete_updates",
                     "crossed_complete_updates", "unfinished_batches")
    for name in required_zero:
        counts.setdefault(name, 0)
    expected = {"source_rows": 75546, "flag_0_rows": 16029, "complete_updates": 59517}
    coverage_ok = all(counts[k] == value for k, value in expected.items())
    result = {
        "expected_counts": expected,
        "coverage_ok": coverage_ok,
        "status": "PASS" if coverage_ok and all(counts[name] == 0 for name in required_zero) else "FAIL",
        "input": prl_path.name,
        "scope": "All supplied AAPL PRL rows; same OrderBook class used by the copied W3 engine",
        "replay_order": ["Raw Timestamp", "Message ID"],
        "crossing_checks": "Only after Flag=1",
        "level_checks": "Full current bid/ask maps compared to independent PRL state after each row",
        "external_reference_book_used": False,
        "counts": dict(counts),
    }
    write_json(out / "order_book_checks.json", result)
    checks = dict(expected, applied_rows=counts["source_rows"],
                  flag_1_rows=expected["complete_updates"])
    checks.update({key: 0 for key in required_zero})
    with (out / "order_book_validation_summary.csv").open("w", newline="", encoding="utf-8") as fp:
        writer = csv.writer(fp)
        writer.writerow(["check", "observed", "expected", "status"])
        for key, target in checks.items():
            observed = counts.get(key, 0)
            writer.writerow([key, observed, target, "PASS" if observed == target else "FAIL"])
        writer.writerow(["two_sided_complete_updates", counts["two_sided_complete_updates"], "", "INFO"])
        writer.writerow(["overall", "", "", result["status"]])
    with (out / "order_book_anomalies.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["line", "kind", "detail"])
        writer.writeheader()
        writer.writerows(anomalies)
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trades", type=Path, required=True)
    parser.add_argument("--book", type=Path, required=True)
    parser.add_argument("--target", type=Decimal, default=Decimal("5"))
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "W3D_AAPL")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O so account and unit checks are enabled")
    for file in (args.trades, args.book):
        if not file.is_file():
            parser.error("Missing input: " + str(file))
    out = args.out.resolve()
    archive = out.with_name(out.name + ".zip")
    if out.exists() or archive.exists():
        parser.error("Choose a fresh --out path to preserve previous results")
    out.mkdir(parents=True)
    snapshot = out / "backtester"
    snapshot.mkdir()
    for name, content in SOURCES.items():
        (snapshot / name).write_text(content + "\n", encoding="utf-8")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(snapshot))
    # Delay imports until the embedded source snapshot is available.
    globals().update(_load_engine_globals(snapshot))
    exec(OVERLAY_SOURCE, globals())
    import run
    cfg = Config()
    unit_status = profit_unit_checks()
    events = run.load_events(str(args.trades), str(args.book))
    if not events:
        raise RuntimeError("No replay events")
    baseline = replay_engine(events, Engine(run.TRADE_START, run.TRADE_STOP, run.END, cfg), run.END)
    candidate = replay_engine(events, ProfitTargetEngine(run.TRADE_START, run.TRADE_STOP, run.END, cfg,
                                                        args.target), run.END)
    # Same-day restart checks are sensitivity checks, not independent test days.
    late = replay_engine(events, ProfitTargetEngine(run.TRADE_START + 1800 * 10**9,
                                                    run.TRADE_STOP, run.END, cfg, args.target), run.END)
    unfavorable = replay_engine(events, ProfitTargetEngine(run.TRADE_START + 1200 * 10**9,
                                                          run.TRADE_STOP, run.END, cfg, args.target), run.END)
    engines = {"baseline": baseline, "profit_target": candidate,
               "restart_10_30": late, "restart_10_20": unfavorable}
    all_results = {}
    for name, engine in engines.items():
        checks = check_engine(engine, cfg)
        result = run.summarize(engine)
        stop = getattr(engine, "profit_stop", None)
        result["profit_stop"] = ({**stop, "time_et": run.et_str(stop["ts"])} if stop else None)
        result["accounting_checks"] = checks
        all_results[name] = result
        destination = out / name
        run.write_outputs(engine, result, str(destination))
        try:
            run.chart(engine, str(destination / "backtest_AAPL_20261103.png"), result)
        except ImportError:
            pass
    evidence = {"generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "method": "Native Python replay using embedded original W3 source plus ProfitTargetEngine",
                "target_dollars": str(args.target), "merged_events": len(events),
                "config": __import__("dataclasses").asdict(cfg),
                "profit_unit_checks": unit_status, "results": all_results}
    audit = audit_book(args.book, type(baseline.book), out)
    counts = audit["counts"]
    replay_counts = Counter(e[2] for e in events)
    replay_ok = (
        replay_counts == {"PRL": 32198, "T": 18386}
        and baseline.finished and bool(baseline.fills)
        and baseline.inventory == 0 and not baseline.orders
        and baseline.strategy.state == "SHUTDOWN"
        and cfg.inventory_limit == 100
        and not any(r[1] == "SUBMIT" and r[3] == "QUOTE" and r[0] >= run.TRADE_STOP
                    for r in baseline.log)
    )
    status = "PASS" if replay_ok and audit["status"] == "PASS" else "REVIEW"
    evidence["w3d_status"] = status
    evidence["replay_checks_passed"] = replay_ok
    evidence["replay_rows"] = dict(replay_counts)
    evidence["order_book_status"] = audit["status"]
    evidence["input_sha256"] = {path.name: sha256(path) for path in (args.trades, args.book)}
    write_json(out / "comparison.json", evidence)
    a, b = all_results["baseline"], all_results["profit_target"]
    report = (
        "# W3 profit-target research comparison\n\n"
        "Both strategies use the same AAPL replay window and execution rules.\n\n"
        "| Metric | Baseline | Profit target |\n| --- | ---: | ---: |\n"
        f"| Gross P&L | {a['gross_pnl']} | {b['gross_pnl']} |\n"
        f"| Net P&L | {a['net_pnl']} | {b['net_pnl']} |\n"
        f"| Costs | {a['costs']} | {b['costs']} |\n"
        f"| Fills | {a['fills']} | {b['fills']} |\n"
        f"| Max absolute inventory | {a['max_abs_inventory']} | {b['max_abs_inventory']} |\n"
        f"| Final inventory | {a['final_inventory']} | {b['final_inventory']} |\n\n"
        "The profit trigger estimates liquidation at the current opposite best price, "
        "subtracts costs already paid and expected closing costs, and triggers at the chosen target. "
        "It cancels normal quotes, sends FLATTEN through the unchanged model, and stops new quoting "
        "for the session. It does not book estimated P&L as realized cash. Final P&L uses actual simulated fills.\n\n"
        f"Profit-exit unit checks: {unit_status}.\n\n"
        f"10:30 restart net P&L: {all_results['restart_10_30']['net_pnl']}. "
        f"10:20 restart net P&L: {all_results['restart_10_20']['net_pnl']}.\n\n"
        "The original fee, loss-limit, cap, ordering and execution rules are retained. "
        "These are same-day, model-dependent results. This is not evidence of reliable profitability "
        "on other days. Queue position and order-entry latency are not modeled.\n"
    )
    (out / "PnL_Comparison.md").write_text(report, encoding="utf-8")
    lines = [
        "# W3D AAPL backtest and order-book validation", "",
        f"**W3D checks: {status}**", "",
        "## Baseline replay", "",
        "The lightweight backtester processes the November 3, 2026 IEX AAPL window from "
        "10:00 to 11:00 ET, including earlier events for book construction. The Week 1 strategy "
        "uses five-level imbalance and inventory skew when quoting, caps inventory at ±100 shares, "
        "and cancels quotes and requests flattening on a confirmed loss breach or scheduled shutdown at 10:59:30 ET.",
        "", "| Metric | Python run |", "| --- | ---: |",
        f"| PRL updates / trade prints fed through session end | {replay_counts['PRL']:,} / {replay_counts['T']:,} |",
        f"| Reached session end | {baseline.finished} |",
        f"| Quote fills / flatten fills | {a['quote_fills']} / {a['flatten_fills']} |",
        f"| Gross P&L / costs / net P&L (USD) | {a['gross_pnl']:.3f} / {a['costs']:.3f} / {a['net_pnl']:.3f} |",
        f"| Maximum absolute / final inventory (shares) | {a['max_abs_inventory']} / {a['final_inventory']} |",
        f"| Open orders at session end | {len(baseline.orders)} |",
        f"| Last flatten fill (ET) | {a['flatten_done_et']} |", "",
        "## Order-book checks", "",
        "The audit processes the entire PRL file with the same OrderBook class used by the baseline. "
        "It compares both price-to-size maps after every replacement or deletion. For each completed "
        "update (flag 1), it checks the best prices and depth against an independent reconstruction. "
        "A two-sided book is locked when best bid equals best ask and crossed when best bid exceeds best ask. "
        "Flag 0 leaves the update open, so those intermediate states are excluded from the crossing count.",
        "", "| Check | Count |", "| --- | ---: |",
    ]
    for label, key in [
        ("PRL rows", "source_rows"), ("Partial rows (flag 0)", "flag_0_rows"),
        ("Completed updates (flag 1)", "complete_updates"),
        ("Two-sided completed updates", "two_sided_complete_updates"),
        ("Locked completed books", "locked_complete_updates"),
        ("Crossed completed books", "crossed_complete_updates"),
        ("Rows with price-level mismatches", "source_to_book_mismatches"),
        ("Best-price mismatches", "bbo_mismatches"), ("Depth mismatches", "depth_mismatches"),
        ("Invalid rows", "invalid_rows"), ("Deletes of absent levels", "deletes_of_absent_levels"),
        ("Unfinished batches at file end", "unfinished_batches"),
    ]:
        lines.append(f"| {label} | {counts.get(key, 0):,} |")
    lines.extend([
        "", "## Files and reproduction", "",
        "The baseline directory contains fills.csv, orders.csv, inventory_pnl.csv and summary.json. "
        "See [validation summary](order_book_validation_summary.csv) for check counts and [audit details](order_book_checks.json) for scope. A header-only anomaly log means no exceptions were found. order_book_anomalies.csv identifies "
        "affected source rows. comparison.json records input hashes, configuration and replay counts. "
        "The optional profit-target experiment and same-day restarts are reported in PnL_Comparison.md.",
        "", "Run with Python 3.10 or later and the original trade and PRL CSVs. Choose a new output path.", "",
        "```bash", "python W3D_AAPL.py --trades data/20261103_trd.csv --book data/20261103_prl.csv --out W3D_results",
        "```", "",
    ])
    (out / "README.md").write_text("\n".join(lines), encoding="utf-8")
    shutil.copyfile(__file__, out / "W3D_AAPL.py")
    (out / "profit_target_extension.py").write_text(
        "from decimal import Decimal\nimport json\n" + OVERLAY_SOURCE, encoding="utf-8")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as handle:
        for file in out.rglob("*"):
            if file.is_file():
                handle.write(file, file.relative_to(out))
    print("\n".join(lines))
    print("Generated package:", archive)
    return 0 if status == "PASS" else 1

def _load_engine_globals(snapshot):
    from engine import Engine
    from strategy import Week1Strategy, Snapshot, CancelAll, Flatten, ACTIVE, HALTED
    from config import Config
    return locals()

if __name__ == "__main__":
    raise SystemExit(main())
