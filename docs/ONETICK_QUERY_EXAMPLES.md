# OneTick query examples for IEX AAPL

All three examples were verified against Asher's full November 3, 2026 files loaded into OneTick-lite. The output below comes from its SQLite queries. Verification against the licensed OneTick server is pending. [Full-day reference counts](../server/dataloaders/REFERENCE_NUMBERS.md)

## Run the examples

Use a configured, licensed OneTick environment with the full November 3 load registered as `IEX`. Set `ONE_TICK_CONFIG` to that environment's configuration file and use a Python interpreter that can import `onetick.query` and `pandas`. For the repository VM, `server/` is mounted at `/vagrant` and the configuration is typically `/vagrant/OMD/client_data/config/one_tick_config.txt`. [OneTick runbook](../server/dataloaders/ONETICK_RUNBOOK.md#6-register-the-iex-database-in-the-locator)

The examples run independently and print the result count and up to three rows. Run the commands from the repository root. Inside the VM, run them from `/vagrant` and use `src/iex_query_examples.py` as the script path.

All three queries select `IEX::AAPL` on November 3. The trades and price-level queries cover the entire UTC day. The VWAP example covers two minutes. The loader uses `COLLECTION_TIME`, sourced from the packet capture timestamp, to index ticks. `SEND_TIME` is the IEX packet send timestamp. [Loader settings](../server/dataloaders/format.cfg) · [Field map](../server/dataloaders/generic)

## 1. Trades (`T`)

Which AAPL trades did the IEX feed report during the day? Each row shows one trade, including its price, size in shares, and IEX trade ID. The full-day load should return **37,651 rows**.

```sh
python3 server/src/iex_query_examples.py trades
```

OneTick-lite returned **37,651 rows**. The first two are shown below. Its `TIMESTAMP` is packet capture time in Unix nanoseconds.

| `TIMESTAMP` (UTC ns) | `PRICE` | `SIZE` |
| ---: | ---: | ---: |
| 1793711378530599936 | 325.33 | 67 |
| 1793711378530641920 | 325.32 | 4 |

## 2. Price-level updates (`PRL`)

How did AAPL's displayed size change at individual IEX price levels? `BUY_SELL_FLAG` is `0` for bid and `1` for ask. `RECORD_TYPE` is `R` to set the level's displayed size or `Z` to delete the level. `EVENT_FLAG=1` marks the last row of an atomic update. The full-day load should return **75,546 rows**.

```sh
python3 server/src/iex_query_examples.py price-levels
```

OneTick-lite returned **75,546 rows**. Its output includes `SIDE` for each update.

| `TIMESTAMP` (UTC ns) | `SIDE` | `PRICE` | `SIZE` |
| ---: | --- | ---: | ---: |
| 1793710862443025920 | ASK | 324.99 | 4 |
| 1793710862445146112 | ASK | 324.99 | 0 |

## 3. One-minute trade VWAP

What price did AAPL trade at on IEX each minute, weighted by the shares traded? OneTick groups `T` ticks from 15:01 to 15:03 UTC into 60-second buckets on the capture clock. Trades with positive `PRICE` and `SIZE` contribute to `VWAP` (`sum(PRICE × SIZE) / sum(SIZE)`), `VOLUME` (total shares), and `NUM_TRADES` (trade tick count). Both minutes have qualifying trades, so expect **2 rows**. The graph uses the `ComputeEp` aggregation pattern from the [common query library](../server/src/onetick_library_queries_common.py#L35).

```sh
python3 server/src/iex_query_examples.py vwap
```

Both OneTick-lite rows matched the CSV reference values to six decimals for VWAP and exactly for volume and trade count. Every full-day trade had positive price and size, so the live query's filter and the OneTick-lite aggregate select the same trades for this dataset.

| Minute (UTC, November 3) | `VWAP` | `VOLUME` | `NUM_TRADES` |
| --- | ---: | ---: | ---: |
| 15:01–15:02 | 331.666884 | 3,853 | 92 |
| 15:02–15:03 | 332.087277 | 5,986 | 136 |

## Reproduce the OneTick-lite check

Run from the repository root. OneTick-lite includes both interval endpoints. The upper bound is one nanosecond before the next minute or day to match the examples' exclusive ends.

```sh
PYTHONPATH=server/dataloaders python3 - <<'PY'
from contextlib import closing
from datetime import datetime, timezone
import onetick_lite as lite

prefix = 'server/dataloaders/example_data/iex_20261103/20261103'
day = int(datetime(2026, 11, 3, tzinfo=timezone.utc).timestamp()) * 10**9
minute = 60 * 10**9
with closing(lite.load_day(prefix + '_trd.csv.gz', prefix + '_prl.csv.gz')) as db:
    end = day + 1440 * minute - 1
    trades = lite.query_trades(db, 'AAPL', day, end)
    levels = lite.query_prl(db, 'AAPL', day, end)
    assert (len(trades), len(levels)) == (37_651, 75_546)
    assert all(row['PRICE'] > 0 and row['SIZE'] > 0 for row in trades)
    print(len(trades), trades[:2])
    print(len(levels), levels[:2])
    for mm, expected in [(1, (331.666884, 3853, 92)), (2, (332.087277, 5986, 136))]:
        start = day + (15 * 60 + mm) * minute
        result = lite.query_vwap(db, 'AAPL', start, start + minute - 1)
        observed = round(result['vwap'], 6), result['volume'], result['trades']
        assert observed == expected
        print(f'15:{mm:02} UTC (VWAP, shares, trades)', observed)
PY
```

- [x] Run all three queries on the full-day OneTick-lite load, confirm both full-day counts and both VWAP rows, and record the output above.
