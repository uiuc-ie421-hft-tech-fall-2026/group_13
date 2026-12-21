# Group 13 AAPL backtester

Run **python -m backtester.benchmarks.verify** from the repository root to reproduce the final AAPL experiments with the bundled data. See the [run instructions](../SUBMISSION.md) and [benchmark report](benchmarks/README.md).

- [Replay](replay/validate.py) runs the baseline, the profit exit and two later starts. The [audit](results/replay/README.md) checks the full price-level file.
- [Benchmarks](benchmarks/benchmark.py) use the same event-driven replay engine and compare fills with the [archived baseline](results/replay/baseline/fills.csv).
- Both versions use [OrderBook](order_book.py). The original Week 2 scripts below keep their own execution and position-close rules for compatibility. Their results are not the final benchmark.

## Original Week 2 harness


A standalone Python backtester for Group 13. It replays parsed IEX data, runs
our market-making strategy, and reports P&L / inventory — **without Strategy
Studio or OneTick**. This is the W2 harness (Asher's stations 2–3).

## Why
Strategy Studio's OneTick path needs a custom vendor-compiled adapter and isn't
available to us yet. This proves the full pipeline — parse → backtest → strategy
→ P&L — works end to end on real data today, and gives Xinning an engine to run
her strategy and validation against now.

## Run it
```bash
python3 backtester/run.py        # defaults to ~/Documents/IEX_DATA/parsed/full
python3 backtester/tests/test_core.py && python3 backtester/tests/test_engine.py
```
Output: `backtester/results/backtest_AAPL_20261103.png` and a metrics table.

## Pieces
- `order_book.py` — L2 book reconstructed from PRL events (also powers validation).
- `strategy.py` — Xinning's Week 1 spec: fair value (mid + 5-level imbalance −
  inventory skew), passive-clamped ±1¢ quotes, hard ±100 cap.
- `engine.py` — event loop, trade-through fills, inventory/P&L, risk halts, flatten.
- `run.py` — loads CSVs, runs the window, charts results.
- `tests/` — 16 unit tests on the book, strategy math, and fill model.

## First run: IEX AAPL, 2026-11-03, 10:00–11:00 ET
| Metric | Value |
|---|---|
| Final P&L (mark-to-mid, flattened) | **−$135.30** |
| Fills | 10 (6 buys, 4 sells) |
| Max abs inventory | 40 shares |
| Halted on −$25 risk limit | yes, at 10:22 |

### What the run shows (this is the point, not the sign of the P&L)
1. **The pipeline works end to end** on real data, and the **risk controls fired
   correctly** (halted at the −$25 limit).
2. **Adverse selection under a naive fill model.** The trade-through fill model
   (a resting quote fills only when a trade prints through it, 100% of the time,
   no queue position) is the *pessimistic bound*: we only ever get filled when
   the market runs us over. Realistic P&L needs queue-position modeling — **Xinning's
   fill-model work.**
3. **A real strategy-design gap:** the loss-limit halt stops new quoting but does
   **not** flatten, so a 40-share long rode from 10:22 to the 10:59:30 shutdown
   while AAPL fell ~$3.50. That dominates the loss. Worth deciding whether the
   loss limit should also flatten.

So the backtester is doing its job: producing an interpretable result that points
to the next concrete decisions. Profitability was never the Week 1 bar — a working
pipeline is.

## Credit
Strategy spec: **Xinning** (W1, merged PR #10). Harness/engine: **Asher**.
Fill model is a first pass and is **Xinning's to refine** (queue position).
Pipeline/text-tick ideas referenced from FIN556 group_01.
