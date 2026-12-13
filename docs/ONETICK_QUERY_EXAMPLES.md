# OneTick query guide for IEX AAPL

Native OneTick is the project's target and the default for both the query examples and the trade validator. OneTick-lite is the temporary SQLite path for developing and checking the workflow while the course license is pending. Select it explicitly with `--lite-db` or, for the in-memory validation smoke test, `--lite-prl`.

Both paths use the same full-day parser output for November 3, 2026 IEX DEEP AAPL. The SQLite queries were run on those files and provide reference values for the first licensed run. [Licensed OneTick setup](#run-on-licensed-onetick) · [Interim SQLite setup](#load-the-data-into-onetick-lite) · [Dataset and reference numbers](../server/dataloaders/REFERENCE_NUMBERS.md)

## Load the data into OneTick-lite

Run these commands from the repository root in a Python environment with `pandas`. The loader creates a fresh database from the two compressed full-day files. The queries and validation reopen that database read-only.

```sh
export PYTHONPATH="server/dataloaders${PYTHONPATH:+:$PYTHONPATH}"
iex_work_dir=$(mktemp -d /tmp/iex-lite.XXXXXX)
export IEX_LITE_DB="$iex_work_dir/iex_aapl_20261103.sqlite"

python3 - <<'PY'
import os
from contextlib import closing
from pathlib import Path

import onetick_lite as lite

data = Path("server/dataloaders/example_data/iex_20261103")
with closing(lite.load_day(
    str(data / "20261103_trd.csv.gz"),
    str(data / "20261103_prl.csv.gz"),
    path=os.environ["IEX_LITE_DB"],
)) as database:
    trades = database.execute("SELECT count(*) FROM trd").fetchone()[0]
    levels = database.execute("SELECT count(*) FROM prl").fetchone()[0]
    print(f"Loaded {trades:,} trades and {levels:,} price-level updates.")
PY
```

The load should report **37,651 trades** and **75,546 price-level updates**. Keep using the same shell so `IEX_LITE_DB` and `PYTHONPATH` are available. The CLI prints the result count and up to three rows. `TIMESTAMP` is packet capture time in Unix nanoseconds. Trades and price levels cover the UTC day. VWAP covers 15:01–15:03 UTC (10:01–10:03 ET). Each window includes its start and excludes its end.

## 1. Trades (`T`)

Each row is a trade reported by IEX. `PRICE` is in dollars and `SIZE` is the number of shares. The full-day query returned **37,651 rows**.

```sh
python3 server/src/iex_query_examples.py trades --lite-db "$IEX_LITE_DB"
```

| `TIMESTAMP` (UTC ns) | `PRICE` | `SIZE` |
| ---: | ---: | ---: |
| 1793711378530599936 | 325.33 | 67 |
| 1793711378530641920 | 325.32 | 4 |

Separate trades can share a capture timestamp. Count each row when computing trade counts or volume.

## 2. Price-level updates (`PRL`)

Each row updates one displayed price level. `SIDE` identifies the bid or ask and `SIZE` gives the resulting displayed shares at that price. A zero size removes the level. For example, the first two rows set the $324.99 ask to 4 shares and then remove it. The full-day query returned **75,546 rows**. [Parser fields and event flags](../server/dataloaders/example_data/iex_20261103/README.md#columns)

```sh
python3 server/src/iex_query_examples.py price-levels --lite-db "$IEX_LITE_DB"
```

| `TIMESTAMP` (UTC ns) | `SIDE` | `PRICE` | `SIZE` |
| ---: | --- | ---: | ---: |
| 1793710862443025920 | ASK | 324.99 | 4 |
| 1793710862445146112 | ASK | 324.99 | 0 |

## 3. One-minute trade VWAP

`VWAP` is `sum(PRICE × SIZE) / sum(SIZE)` for each minute on the capture clock. `VOLUME` is the number of shares traded and `NUM_TRADES` is the number of trade rows. The query returned **2 rows**, with the minute labeled by its UTC start time.

```sh
python3 server/src/iex_query_examples.py vwap --lite-db "$IEX_LITE_DB"
```

| `MINUTE_START_UTC` (November 3) | `VWAP` | `VOLUME` | `NUM_TRADES` |
| --- | ---: | ---: | ---: |
| 15:01 | 331.666884 | 3,853 | 92 |
| 15:02 | 332.087277 | 5,986 | 136 |

Both rows agree with the parser CSV to six decimal places for VWAP and exactly for volume and trade count. All trades in this load have positive price and size.

## Run on licensed OneTick

These commands assume the course provides a licensed Linux OneTick environment and maps the repository's `server/` folder to `/vagrant`. Use a Python interpreter compatible with the installed OneTick build and with `pandas` installed. The scripts use the native `onetick.query` module and initialize `OneTickLib` with the configuration named by `ONE_TICK_CONFIG`. [OneTick Python setup](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/python.html#environment-setup) · [OneTick Python API](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/onetick.query.api.python.html#configuring-the-api)

```sh
cd /vagrant
export INSTALL_DIR=/vagrant/OMD
export ONE_TICK_CONFIG="$INSTALL_DIR/client_data/config/one_tick_config.txt"
onetick_bin="$INSTALL_DIR/one_market_data/one_tick/bin"
export LD_LIBRARY_PATH="$onetick_bin${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PYTHONPATH="$onetick_bin/python:$onetick_bin${PYTHONPATH:+:$PYTHONPATH}"
python3 -c 'import onetick.query as otq; lib = otq.OneTickLib(None); print("OneTick client initialized")'
```

Have the environment owner configure the `IEX` locator entry and check that it covers November 3, 2026. For a OneTick archive, `TICK_TIMESTAMP_TYPE="NANOS"` preserves the primary timestamp at nanosecond precision. The repository's loader format selects `Packet Capture Time` with `time_index=0` and points to `/vagrant/dataloaders/generic`. If the checkout is mounted elsewhere, point `config` in a copy of the format file to the corresponding `generic` file. [Project locator template](../server/dataloaders/example_locator.server) · [Project format](../server/dataloaders/format.cfg) · [OneTick locator variables](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/locator_variables.html)

If the day is already loaded, start with the read-back queries below. For an empty archive for this date, pass both full-day files to the ASCII daily loader together. The two files have distinct tick types, `T` and `PRL`, and use the same format. The vendor documents gzip input. If the course build needs plain CSV, decompress both files and use those paths after `-files`. [OneTick ASCII daily loader](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/asciiloader.html#ascii-daily-loader) · [Project field map](../server/dataloaders/generic)

```sh
data=dataloaders/example_data/iex_20261103
"$onetick_bin/ascii_loader_daily.exe" -dbname IEX -datadate 20261103 \
  -format dataloaders/format.cfg \
  -files "$data/20261103_trd.csv.gz" "$data/20261103_prl.csv.gz"
```

Run the examples with the default native `onetick.query` backend.

```sh
python3 src/iex_query_examples.py trades
python3 src/iex_query_examples.py price-levels
python3 src/iex_query_examples.py vwap
```

The expected counts and values are the ones above. For raw ticks the script uses UTC and requests `time_as_nsec=True`. The native API returns the primary time as `Time` in its NumPy output, which the script exposes as `TIMESTAMP`. It also reports any error returned for `IEX::AAPL`. The `T` field map adds `TRADE_ID` and the `PRL` field map exposes `BUY_SELL_FLAG` (`0` bid, `1` ask), `RECORD_TYPE`, and `EVENT_FLAG`. Compare the native `ComputeEp` VWAP rows by their bucket intervals. With the documented default of end-of-bucket timestamps, `15:02` and `15:03` correspond to the SQLite rows labeled `15:01` and `15:02`. [OneTick output structure](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/onetick_python_output_structs.html) · [OneTick aggregation parameters](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/ep_guide/EP/AggregationParams.htm)

## Validate the loaded trades

The validator compares the 10:00–10:15 ET trades against the parser CSV and saves a plot and JSON result. The handoff records which checks still need the licensed build. [Validation commands and results](ONETICK_TRADE_VALIDATION.md) · [OneTick handoff and gaps](ONETICK_WEEK4_HANDOFF.md)
