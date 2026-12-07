# OneTick query examples for IEX AAPL

**Draft. Live verification is pending access to Asher's full November 3, 2026 load.** The sample values below come from the bundled AAPL parser CSVs. The trade and price-level totals are full-day source counts. [Sample data and reference counts](../server/dataloaders/example_data/iex_20261103/README.md)

## Run the examples

Use a configured, licensed OneTick environment with the full November 3 load registered as `IEX`. Set `ONE_TICK_CONFIG` to that environment's configuration file and use a Python interpreter that can import `onetick.query` and `pandas`. For the repository VM, `server/` is mounted at `/vagrant` and the configuration is typically `/vagrant/OMD/client_data/config/one_tick_config.txt`. [OneTick runbook](../server/dataloaders/ONETICK_RUNBOOK.md#6-register-the-iex-database-in-the-locator)

The examples run independently and print the result count and up to three rows. Run the commands from the repository root. Inside the VM, run them from `/vagrant` and use `src/iex_query_examples.py` as the script path.

All three queries select `IEX::AAPL` on November 3. The trades and price-level queries cover the entire UTC day. The VWAP example covers two minutes. The loader uses `COLLECTION_TIME`, sourced from the packet capture timestamp, to index ticks. `SEND_TIME` is the IEX packet send timestamp. [Loader settings](../server/dataloaders/format.cfg) · [Field map](../server/dataloaders/generic)

## 1. Trades (`T`)

Which AAPL trades did the IEX feed report during the day? Each row shows one trade, including its price, size in shares, and IEX trade ID. The full-day load should return **37,651 rows**.

```sh
python3 server/src/iex_query_examples.py trades
```

Selected fields from the bundled CSV, mapped to OneTick column names.

| `COLLECTION_TIME` (UTC, November 3) | `PRICE` | `SIZE` | `TRADE_ID` |
| --- | ---: | ---: | --- |
| 15:00:02.137959936 | 331.035 | 1 | 620995 |
| 15:00:02.547845888 | 331.060 | 4 | 621142 |

## 2. Price-level updates (`PRL`)

How did AAPL's displayed size change at individual IEX price levels? `BUY_SELL_FLAG` is `0` for bid and `1` for ask. `RECORD_TYPE` is `R` to set the level's displayed size or `Z` to delete the level. `EVENT_FLAG=1` marks the last row of an atomic update. The full-day load should return **75,546 rows**.

```sh
python3 server/src/iex_query_examples.py price-levels
```

Selected fields from the bundled CSV, mapped to OneTick column names.

| `COLLECTION_TIME` (UTC, November 3) | `PRICE` | `SIZE` | `RECORD_TYPE` | `EVENT_FLAG` | `BUY_SELL_FLAG` |
| --- | ---: | ---: | --- | ---: | ---: |
| 15:00:04.801422080 | 331.030 | 40 | R | 1 | 0 |
| 15:00:04.935344128 | 331.030 | 0 | Z | 1 | 0 |

## 3. One-minute trade VWAP

What price did AAPL trade at on IEX each minute, weighted by the shares traded? OneTick groups `T` ticks from 15:01 to 15:03 UTC into 60-second buckets on the capture clock. Trades with positive `PRICE` and `SIZE` contribute to `VWAP` (`sum(PRICE × SIZE) / sum(SIZE)`), `VOLUME` (total shares), and `NUM_TRADES` (trade tick count). Both minutes have qualifying trades, so expect **2 rows**. The graph uses the `ComputeEp` aggregation pattern from the [common query library](../server/src/onetick_library_queries_common.py#L35).

```sh
python3 server/src/iex_query_examples.py vwap
```

These aggregates were computed from the bundled trade CSV for the two complete minutes in the query window.

| Minute (UTC, November 3) | `VWAP` | `VOLUME` | `NUM_TRADES` |
| --- | ---: | ---: | ---: |
| 15:01–15:02 | 331.666884 | 3,853 | 92 |
| 15:02–15:03 | 332.087277 | 5,986 | 136 |

## Record the live run

Run all three commands after the full load is available. The runner exits with an error when the result count differs from the expected count. The bundled slice has 576 trades and 865 PRL updates, so those counts indicate the slice was loaded. For VWAP, compare the volume, trade count, and rounded VWAP for both reference minutes. Record the run date, OneTick version, observed counts, and a sample of the actual output from each query here.
