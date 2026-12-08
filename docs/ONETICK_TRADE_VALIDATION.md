# Validate IEX AAPL trades against the parser CSV

## Full-day OneTick-lite result

Loaded Asher's committed trade and price-level files into OneTick-lite and ran the validator for **10:00–10:15 ET on November 3, 2026**. The SQLite query returned **1,745 trades**. All matched the parsed CSV by capture timestamp, size, and price. The OneTick-lite query returns those three fields. The licensed OneTick path also checks trade ID.

```text
MATCH | 1,745 matched | 0 CSV only | 0 OneTick-lite only | CSV capture clock
```

[Saved trade validation plot](iex_aapl_20261103_trade_validation.png)

Reproduce this result from the repository root with `pandas`, `pytz`, and `matplotlib` installed:

```sh
PYTHONPATH=server/dataloaders python3 server/src/validate_iex_trades.py \
  server/dataloaders/example_data/iex_20261103/20261103_trd.csv.gz \
  --lite-prl server/dataloaders/example_data/iex_20261103/20261103_prl.csv.gz \
  --start 10:00 --end 10:15 --output docs/iex_aapl_20261103_trade_validation.png
```

Both series use capture time, so they overlap. Comparing an IEX event-time series with a capture-time series will shift the trades by roughly 37 seconds. [Timestamp and reference notes](../server/dataloaders/REFERENCE_NUMBERS.md)

## Run against licensed OneTick

Run the validator in the licensed OneTick Python environment used for the [Week 2 examples](ONETICK_QUERY_EXAMPLES.md). It needs `onetick.query`, `pandas`, `pytz`, and `matplotlib`. Use Asher's `20261103_trd.csv` from the capture used for the database load.

From the repository root, run:

```sh
python3 server/src/validate_iex_trades.py /path/to/20261103_trd.csv \
  --start 10:00 --end 10:15 --output aapl_1000_1015.png
```

In the repository VM, use `src/validate_iex_trades.py` from `/vagrant`. The bounds are Eastern time on November 3, 2026. The start is inclusive and the end is exclusive. The script converts both bounds to UTC before querying `IEX::AAPL` tick type `T`.

The PNG overlays the trades by time and price. The title and terminal show how many trades matched, appeared only in the CSV, or appeared only in OneTick. Each match requires the same timestamp in nanoseconds, trade ID, size, and price. The comparison counts repeated rows individually. A match exits with status `0`. A mismatch or two empty series exits with status `1`.

## Check the load clock

The [checked-in loader configuration](../server/dataloaders/format.cfg) uses `time_index=0`, so the default `--clock capture` compares OneTick's primary `TIMESTAMP` to `Packet Capture Time` in the CSV. If the load used `time_index=1`, use `--clock send`. If it used `time_index=3`, use `--clock event`.

The script prints the median difference between OneTick's `TIMESTAMP` and the stored `COLLECTION_TIME` and `SEND_TIME` when those fields are returned. It skips blank clock readings and reports the offset as unavailable if the column has no valid timestamps. A capture-clock load should show about `0 s` against collection time and about `+37 s` against send time. The validator compares the original timestamps on the selected clock, with no fixed offset applied.

## Smoke test with the bundled slice

If the database contains the bundled five-minute slice, use its matching source file and the capture clock:

```sh
python3 server/src/validate_iex_trades.py \
  server/dataloaders/example_data/iex_20261103/aapl_1000_1005_trd.csv \
  --start 10:00 --end 10:05 --output aapl_smoke.png
```

Expect **576 matched trades** and zero unmatched rows for that slice. The full-day comparison above is verified in OneTick-lite. The licensed OneTick run is pending access to the configured environment.
