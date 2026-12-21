from decimal import Decimal
import json

from .engine import Engine
from .strategy import Week1Strategy, Snapshot, CancelAll, Flatten, ACTIVE, HALTED
from .config import Config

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
