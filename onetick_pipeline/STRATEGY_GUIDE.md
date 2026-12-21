# Plugging in your own trading strategy

The unified command can backtest **your own strategy** against real OneTick data.
You write one Python file; the pipeline parses the feed, loads it into OneTick,
replays the verified book/trade events through your strategy over the
**10:00–11:00 ET** window, and reports P&L — the same path the built-in Group 13
strategy uses.

```bash
python3 market.pyz run \
    --timeline 20250430 --tickers AAPL --venue NASDAQ \
    --strategy-file my_strategy.py
```

`--timeline` also accepts `week:YYYYMMDD`, `month:YYYYMM`, or a `YYYYMMDD-YYYYMMDD`
range, and `--tickers` a comma-separated list — each (day × ticker) is backtested
and the results are aggregated.

## The file

Your file must define, at module level, **either**:

```python
STRATEGIES = [("my_name", MyEngine), ("variant", MyOtherEngine)]
```

or a single strategy:

```python
STRATEGY = MyEngine            # named via STRATEGY_NAME = "my_name", else the file stem
```

Each name may be `[A-Za-z0-9_]`, ≤32 chars, and becomes a result column.

## The engine contract

Each `EngineClass` is constructed as:

```python
EngineClass(start_ns, flat_deadline_ns, end_ns, cfg)   # cfg is a config.Config
```

- `start_ns` / `end_ns` — backtest window bounds (ns since epoch, UTC).
- `flat_deadline_ns` — be flat by here (the built-ins use `end_ns − 30s`).

and must support the methods the replay driver and scorer use:

```python
replay_engine(events, engine, end_ns):   # calls, in event order:
    engine.on_prl(ts, level, price_ticks, size, action, side)   # book update
    engine.on_trade(ts, price_px4, size)                        # trade print
    engine.advance(end_ns)                                      # finalize / flatten

check_engine(engine, cfg)   # asserts accounting invariants, returns {"accounting": "PASS", ...}
report(path, engine, clock) # writes reports/<name>/orders.csv etc.
```

Prices are integer ticks ($0.01); money is integer `px4` (1e-4 $).

## The easy, safe way: subclass the shipped engine

You almost never want to re-implement fills, FIFO P&L, and the accounting checks.
Subclass **`engine.Engine`** (the baseline market-maker) or
**`profit_target_extension.ProfitTargetEngine`**, and change a parameter or the
`Config`. That keeps the proven model, so `check_engine`'s accounting self-check
still passes.

```python
import dataclasses
from engine import Engine
from profit_target_extension import ProfitTargetEngine

class WideSpread(Engine):                 # quote 2 ticks off mid instead of 1
    def __init__(self, start_ns, flat_deadline_ns, end_ns, cfg):
        super().__init__(start_ns, flat_deadline_ns, end_ns,
                         dataclasses.replace(cfg, half_spread_ticks=2))

class Target10(ProfitTargetEngine):       # take profit at $10 instead of $5
    def __init__(self, start_ns, flat_deadline_ns, end_ns, cfg):
        super().__init__(start_ns, flat_deadline_ns, end_ns, cfg, target_dollars=10)

STRATEGIES = [("wide_spread", WideSpread), ("target_10", Target10)]
```

Tunable `Config` fields (see `config.py`) include `half_spread_ticks`,
`base_size`, `inventory_limit`, `max_spread_ticks`, `loss_limit_px4`,
`imbalance_depth`. Use `dataclasses.replace(cfg, field=value)` to change them.

For deeper changes, override behavior hooks like `_mark(ts)` (what
`ProfitTargetEngine` does to add a profit exit) rather than the accounting core.

A ready-to-copy version of the two strategies above ships as **`example_strategy.py`**.

## What you get back

Per strategy name, per (day × ticker): `net_pnl`, `fills`, `costs`,
`final_inventory`, and `accounting: PASS`. The run writes `combined.csv` +
`summary.json`, and prints total net P&L per strategy.

## Notes & limits

- This fits **order-book market-making** strategies (quote/fill/flatten on an L2
  book + trades). It is not a general framework for arbitrary paradigms.
- The window is fixed at **10:00–11:00 ET** per day.
- `--strategy-file` is for **IEX / NASDAQ** (CME is parser-probe only).
- Your file is imported inside the bundle, so `from engine import ...`,
  `from config import Config`, `from strategy import ...` all resolve.
