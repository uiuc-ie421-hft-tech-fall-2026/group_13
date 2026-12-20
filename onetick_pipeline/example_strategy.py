"""Example custom strategy for `market.pyz run --strategy-file`.

Copy this file, edit it, and pass it to the unified command:

    python3 market.pyz run --timeline 20250430 --tickers AAPL --venue NASDAQ \
        --strategy-file example_strategy.py

A strategy file defines a module-level:

    STRATEGIES = [(name, EngineClass), ...]     # or:  STRATEGY = EngineClass

Each EngineClass is constructed by the backtest as

    EngineClass(start_ns, flat_deadline_ns, end_ns, Config())

and must work with replay_engine()/check_engine()/report(). The simplest, safest
way to write one is to subclass the shipped engine.Engine (or
profit_target_extension.ProfitTargetEngine) and change a parameter or the Config.
That keeps the proven fill + FIFO-P&L + accounting model, so the per-run accounting
self-check still passes. See STRATEGY_GUIDE.md for the full contract.
"""
import dataclasses

from engine import Engine
from profit_target_extension import ProfitTargetEngine


class WideSpreadEngine(Engine):
    """Baseline market-maker, but quotes 2 ticks off mid instead of 1."""

    def __init__(self, start_ns, flat_deadline_ns, end_ns, cfg):
        super().__init__(start_ns, flat_deadline_ns, end_ns,
                         dataclasses.replace(cfg, half_spread_ticks=2))


class Target10Engine(ProfitTargetEngine):
    """Profit-target exit, but takes profit at $10 of locked-in net instead of $5."""

    def __init__(self, start_ns, flat_deadline_ns, end_ns, cfg):
        super().__init__(start_ns, flat_deadline_ns, end_ns, cfg, target_dollars=10)


# The backtest runs each (name, class) over the window and reports P&L per name.
STRATEGIES = [
    ("wide_spread", WideSpreadEngine),
    ("target_10", Target10Engine),
]
