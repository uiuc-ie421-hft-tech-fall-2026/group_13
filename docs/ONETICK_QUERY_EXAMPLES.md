# OneTick query guide for IEX AAPL

This guide shows how to load and query a full day of Apple (`AAPL`) market data from the IEX DEEP feed on November 3, 2026. The repository contains two compressed parser outputs for that day, one for trades and one for price-level updates. [Dataset and reference numbers](../server/dataloaders/REFERENCE_NUMBERS.md)

- **With a OneTick license**, run the scripts with their default native OneTick backend. [Licensed OneTick setup](#run-on-licensed-onetick)
- **While the license is pending**, load the same data into OneTick-lite, the project's SQLite store, and pass `--lite-db` with your database path. The results below come from this run. [SQLite setup](#load-the-data-into-onetick-lite)

## Load the data into OneTick-lite

Use Bash or Zsh from the repository root, the directory containing `README.md` and `server/`. The examples need Python 3 and `pandas`. To install the packages for both the queries and the validation figure in your Python environment, run `python3 -m pip install pandas pytz matplotlib`.

The loader creates a fresh SQLite file in a temporary directory. Keep using the same shell for the queries and validation so they can read that file using `IEX_LITE_DB`.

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

The load should report **37,651 trades** and **75,546 price-level updates**. Each example prints a total row count and up to three sample rows. For raw ticks, `TIMESTAMP` records when the packet was captured, in nanoseconds since the Unix epoch. The trades and price-level queries cover the full UTC day. Query windows include their start and exclude their end.

## 1. Trades (`T`)

Each row is a trade reported by IEX. The full-day query returned **37,651 rows**.

```sh
python3 server/src/iex_query_examples.py trades --lite-db "$IEX_LITE_DB"
```

| `TIMESTAMP` (UTC ns) | `PRICE` (USD per share) | `SIZE` (shares) |
| ---: | ---: | ---: |
| 1793711378530599936 | 325.33 | 67 |
| 1793711378530641920 | 325.32 | 4 |

Separate trades can share a capture timestamp. Count each row when computing trade counts or volume.

## 2. Price-level updates (`PRL`)

Each row sets the number of shares available at a price on the buy (`BID`) or sell (`ASK`) side of the order book. A size of zero removes that price level. The first two rows below set the $324.99 ask to four shares and then remove it. The full-day query returned **75,546 rows**. [Parser fields and event flags](../server/dataloaders/example_data/iex_20261103/README.md#columns)

```sh
python3 server/src/iex_query_examples.py price-levels --lite-db "$IEX_LITE_DB"
```

| `TIMESTAMP` (UTC ns) | `SIDE` | `PRICE` (USD per share) | `SIZE` (shares) |
| ---: | --- | ---: | ---: |
| 1793710862443025920 | ASK | 324.99 | 4 |
| 1793710862445146112 | ASK | 324.99 | 0 |

## 3. One-minute trade VWAP

Volume-weighted average price (VWAP) gives larger trades more weight. Each minute's value is `sum(PRICE × SIZE) / sum(SIZE)`. The query covers 15:01–15:03 UTC (10:01–10:03 EST) and returned **two rows**, one for each minute on the capture clock.

```sh
python3 server/src/iex_query_examples.py vwap --lite-db "$IEX_LITE_DB"
```

| `MINUTE_START_UTC` (November 3) | `VWAP` (USD per share) | `VOLUME` (shares) | `NUM_TRADES` |
| --- | ---: | ---: | ---: |
| 15:01 | 331.666884 | 3,853 | 92 |
| 15:02 | 332.087277 | 5,986 | 136 |

Both rows agree with the parser CSV to six decimal places for VWAP and exactly for volume and trade count. All trades in this load have positive price and size.

## Run on licensed OneTick

### Connect the Python client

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

### Register and load the IEX archive

The locator tells OneTick where to find a database. Have the environment owner configure the `IEX` locator entry to cover November 3, 2026 with `TICK_TIMESTAMP_TYPE="NANOS"` so the archive preserves nanoseconds. [Project locator template](../server/dataloaders/example_locator.server) · [OneTick locator variables](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/locator_variables.html)

The loader uses `time_index=0` to select `Packet Capture Time` and reads field mappings from `/vagrant/dataloaders/generic`. If the checkout is mounted elsewhere, point `config` in a copy of the format file to the corresponding `generic` file. [Project format](../server/dataloaders/format.cfg) · [Field map](../server/dataloaders/generic)

If the day is already loaded, start with the read-back queries below. For an empty archive for this date, pass both full-day files to the ASCII daily loader together. The two files have distinct tick types, `T` and `PRL`, and use the same format. The vendor documents gzip input. If the course build needs plain CSV, decompress both files and use those paths after `-files`. [OneTick ASCII daily loader](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/asciiloader.html#ascii-daily-loader) · [Project field map](../server/dataloaders/generic)

```sh
data=dataloaders/example_data/iex_20261103
"$onetick_bin/ascii_loader_daily.exe" -dbname IEX -datadate 20261103 \
  -format dataloaders/format.cfg \
  -files "$data/20261103_trd.csv.gz" "$data/20261103_prl.csv.gz"
```

### Run the native queries

Run these commands from `/vagrant`. The scripts use native `onetick.query` by default.

```sh
python3 src/iex_query_examples.py trades
python3 src/iex_query_examples.py price-levels
python3 src/iex_query_examples.py vwap
```

Use the counts and values above to check your results. The scripts request UTC timestamps with `time_as_nsec=True` and expose the native output column `Time` as `TIMESTAMP`. Native trade rows also include `TRADE_ID`. Native price-level rows include `BUY_SELL_FLAG` (`0` bid, `1` ask), `RECORD_TYPE`, and `EVENT_FLAG`. [OneTick output structure](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/onetick_python_output_structs.html) · [Field map](../server/dataloaders/generic)

Compare VWAP rows by their time intervals. With OneTick's default end-of-minute labels, `15:02` and `15:03` correspond to the SQLite rows labeled `15:01` and `15:02`. [OneTick aggregation parameters](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/ep_guide/EP/AggregationParams.htm)

## Validate the loaded trades

The validator compares the 10:00–10:15 ET trades against the parser CSV and saves a plot and JSON result. The handoff records which checks still need the licensed build. [Validation commands and results](ONETICK_TRADE_VALIDATION.md) · [OneTick handoff and gaps](ONETICK_WEEK4_HANDOFF.md)
