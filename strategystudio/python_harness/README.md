# Week 2 lightweight Python harness deliverable

This directory implements the updated Week 2 path that does not depend on the
Strategy Studio SDK. It streams the parsed November 3, 2026 AAPL files, calls
the Week 1 strategy callbacks, reconstructs the IEX price-level book, and emits
reproducible validation evidence.

The production backtest harness remains Asher's integration task. The runner
here is intentionally small: it proves that the data path and callback contract
work end to end, while keeping execution simulation separate.

## Delivered components

- `week2_harness/feed.py` validates and streams `T` and `PRL` CSV rows. It
  merges them by `Raw Timestamp`, then `Message ID`, without loading both files
  into memory.
- `week2_harness/order_book.py` applies full price-level replacements and
  deletions, validates the book only after a completed PRL batch, and reports
  locked/crossed states and source-to-state reconciliation failures.
- `week2_harness/strategy.py` exposes `on_trade`, `on_book_update`, `on_timer`,
  `on_fill`, `on_pnl`, and `finish`. It implements the frozen Week 1 quote,
  imbalance, inventory, staleness, spread, shutdown, and flattening rules as
  desired intents.
- `run_backtest.py` provides the runnable integration smoke test.
- `validate_order_book.py` provides the standalone consistency check that does
  not require Asher's harness.
- `tests/` covers feed ordering, half-cent trades, PRL batch handling, crossed
  book detection, passive quotes, the inventory cap, stale-data cancellation,
  and an end-to-end replay.
- `reports/` contains the results produced from the supplied CSV files.

## Agreed tick contract

The implementation uses the following contract from the parser output and the
observed data:

| Field | Meaning used here |
| --- | --- |
| `Raw Timestamp` | IEX event time in Unix nanoseconds; primary replay key. |
| `Message ID` | Global parser sequence; tie-breaker for equal timestamps. |
| `Tick Type=T` | Trade callback input. Trade prices retain 1/10,000-dollar precision because this file contains half-cent executions. |
| `Tick Type=PRL` | Full displayed quantity at one price level. |
| `ASK=0` / `ASK=1` | Bid side / ask side. |
| `Record Type=R` | Set or replace the level with a positive `Size`. |
| `Record Type=Z` | Delete the level; `Size` must be zero. |
| `Flag=0` / `Flag=1` | More rows remain in the logical PRL batch / this row completes the batch. |

All rows in a PRL batch are applied before checking `best bid < best ask` or
asking the strategy to quote. This avoids treating an intermediate multi-row
update as a real market state.

## Reproduce the results

Run these commands from this directory with Python 3.10 or later:

```powershell
python validate_order_book.py `
  --book "D:\UIUC\IE 421\W2\20261103_prl.csv" `
  --output "reports\20261103_order_book_validation.json" `
  --anomalies "reports\20261103_order_book_anomalies.csv"
```

```powershell
python run_backtest.py `
  --trades "D:\UIUC\IE 421\W2\20261103_trd.csv" `
  --book "D:\UIUC\IE 421\W2\20261103_prl.csv" `
  --summary "reports\20261103_replay_summary.json" `
  --quotes-output "reports\20261103_quote_intents.csv" `
  --mode full `
  --depth 5
```

```powershell
python -m unittest discover -s tests -v
```

The runner supports all three frozen configurations through `--mode`:
`symmetric`, `imbalance`, and `full`. The `--depth` option accepts `1`, `3`,
`5`, or `10`, so the later depth robustness check does not require code changes.

## Asher integration contract

The final harness can instantiate `Week1Strategy` and call:

```python
strategy.on_book_update(book_event)
strategy.on_trade(trade_event)
strategy.on_timer(timer_timestamp_ns)
strategy.on_fill(fill_id=fill_id, side=side, quantity=quantity, price_ticks=price, timestamp_ns=ts)
strategy.on_pnl(realized=realized, unrealized=unrealized, timestamp_ns=ts)
strategy.on_flatten_rejected(timestamp_ns=ts)
strategy.finish(timestamp_ns=end_ts)
```

The market-data and timer methods are exercised by the current runner. It asks
`next_timer_ns(...)` for the next required clock callback, so a quiet market
cannot leave a quote beyond the 500 ms age or 1,000 ms stale-data limits.
`on_fill` and `on_pnl` are ready for Asher's execution simulator. Each callback
returns zero or more `QuoteIntent` objects. `QUOTE` describes the desired
bid/ask state, `CANCEL_ALL` requests removal of active quotes, and `FLATTEN`
requests a marketable-limit order against the current opposite best price.

The adapter must preserve these risk rules:

1. Maintain at most one working order per side.
2. Cancel an old order and wait for its acknowledgement before submitting its
   replacement.
3. Call `on_fill` for every partial or complete fill with a stable, unique
   `fill_id`. Duplicate IDs are ignored so inventory cannot be updated twice.
4. Own the documented fee/cost model and call `on_pnl` with its marked result.
5. Schedule every timestamp returned by `next_timer_ns(...)`, including the
   shutdown boundary, even when no market event arrives.
6. Execute `FLATTEN` intents and report any unfilled residual at the final mid.
   If a liquidation order is rejected, call `on_flatten_rejected`; partial or
   late fills passed through `on_fill` generate an updated residual intent.
7. Log orders, cancel acknowledgements, fills, rejects, inventory, and P&L.

The pairing session should explicitly confirm the event object type, cancel
acknowledgement flow, fill schema, inventory owner, error policy, output paths,
and cost model. That human pairing is the only Week 2 acceptance item that
cannot be completed by this repository alone.

## Current boundary

This deliverable does not fabricate fills or P&L. Historical market trades do
not prove that the strategy's passive orders would have filled, and the updated
requirement assigns the execution adapter to the shared harness. The current
results therefore cover callback execution, desired quotes, timer-driven risk
gating, and structural PRL consistency; fill rate, realized spread, holding
time, markouts, and P&L remain unavailable until the execution model is
connected. Worst-case inventory safety also depends on the adapter honoring
cancel acknowledgements and maintaining at most one working order per side.

No independent reference BBO/order-book file was supplied. The validator proves
that the PRL stream is structurally coherent, reconstructs without locked or
crossed completed states, and reconciles each applied level to its source row;
it does not claim an external golden-book comparison.

See `VALIDATION_RESULTS.md` for the observed results and limitations.

