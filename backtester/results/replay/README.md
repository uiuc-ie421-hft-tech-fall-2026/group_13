# AAPL backtest and order-book validation

**checks: PASS**

## Baseline replay

The lightweight backtester processes the November 3, 2026 IEX AAPL window from 10:00 to 11:00 ET, including earlier events for book construction. The Week 1 strategy uses five-level imbalance and inventory skew when quoting, caps inventory at ±100 shares, and cancels quotes and requests flattening on a confirmed loss breach or scheduled shutdown at 10:59:30 ET.

| Metric | Python run |
| --- | ---: |
| PRL updates / trade prints fed through session end | 32,198 / 18,386 |
| Reached session end | True |
| Quote fills / flatten fills | 14 / 3 |
| Gross P&L / costs / net P&L (USD) | -28.390 / 0.284 / -28.674 |
| Maximum absolute / final inventory (shares) | 67 / 0 |
| Open orders at session end | 0 |
| Last flatten fill (ET) | 10:08:39.094120228 |

## Order-book checks

The audit processes the entire PRL file with the same OrderBook class used by the baseline. It compares both price-to-size maps after every replacement or deletion. For each completed update (flag 1), it checks the best prices and depth against an independent reconstruction. A two-sided book is locked when best bid equals best ask and crossed when best bid exceeds best ask. Flag 0 leaves the update open, so those intermediate states are excluded from the crossing count.

| Check | Count |
| --- | ---: |
| PRL rows | 75,546 |
| Partial rows (flag 0) | 16,029 |
| Completed updates (flag 1) | 59,517 |
| Two-sided completed updates | 57,301 |
| Locked completed books | 0 |
| Crossed completed books | 0 |
| Rows with price-level mismatches | 0 |
| Best-price mismatches | 0 |
| Depth mismatches | 0 |
| Invalid rows | 0 |
| Deletes of absent levels | 0 |
| Unfinished batches at file end | 0 |

## Files and reproduction

The baseline directory contains fills.csv, orders.csv, inventory_pnl.csv and summary.json. See [validation summary](order_book_validation_summary.csv) for check counts and [audit details](order_book_checks.json) for scope. A header-only anomaly log means no exceptions were found. order_book_anomalies.csv identifies affected source rows. comparison.json records input hashes, configuration and replay counts. The optional profit-target experiment and same-day restarts are reported in PnL_Comparison.md.

Run with Python 3.10 or later and the original trade and PRL CSVs. Choose a new output path.

```bash
python -m backtester.replay.validate --trades data/20261103_trd.csv --book data/20261103_prl.csv --out replay_new
```
