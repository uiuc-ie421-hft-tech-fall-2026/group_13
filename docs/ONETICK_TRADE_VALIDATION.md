# Validate IEX AAPL trades against the parser CSV

The validator checks that trades read back from the database match the original parsed file. It queries native OneTick by default. Until the course license is available, `--lite-db` runs the same comparison against OneTick-lite, the project's SQLite store. [Native OneTick validation command](#repeat-on-licensed-onetick)

## Week 4 result on OneTick-lite

After the full November 3, 2026 AAPL load, the validator matched all **1,745 trades** from **10:00–10:15 EST (15:00–15:15 UTC)**. Each match required the same capture timestamp in nanoseconds, size in shares, and price in USD per share. Repeated rows counted individually. Both sources totaled **82,746 shares** at a volume-weighted average price of **$332.660354 per share**. [JSON results](iex_aapl_20261103_trade_validation.json)

![IEX AAPL trade prices in USD per share from 10:00 to 10:15 EST (UTC−05:00). The SQLite open circles overlap the parsed CSV points. All 1,745 trades matched.](iex_aapl_20261103_trade_validation.png)

*IEX AAPL trade validation, November 3, 2026. Filled points show prices from the parsed CSV and open circles show prices read back from OneTick-lite. The series use packet capture time displayed in Eastern Standard Time (UTC−05:00). The match count also checks trade size.*

Use the same timestamp column on both sides of the comparison. In these files, the capture clock runs about 37 seconds ahead of the IEX event clock. [Reference numbers and timing](../server/dataloaders/REFERENCE_NUMBERS.md)

## Reproduce the SQLite run

Load the full day using the query guide. From the repository root, run the command below in the same shell, with `IEX_LITE_DB` and `PYTHONPATH` still set. Use a Python environment with `pandas`, `pytz`, and `matplotlib`. [Load instructions](ONETICK_QUERY_EXAMPLES.md#load-the-data-into-onetick-lite)

```sh
python3 server/src/validate_iex_trades.py \
  server/dataloaders/example_data/iex_20261103/20261103_trd.csv.gz \
  --lite-db "$IEX_LITE_DB" --start 10:00 --end 10:15 \
  --output docs/iex_aapl_20261103_trade_validation.png \
  --results docs/iex_aapl_20261103_trade_validation.json
```

The window includes `10:00` and ends just before `10:15` Eastern time. `--output` saves the figure as a 300 dpi PNG and `--results` saves a JSON summary of the window, clock, fields, counts, and totals. Exit status `0` means all rows matched. Status `1` means the comparison found mismatches or both sources were empty.

For a quick five-minute check, `--lite-prl` loads the two bundled sample CSVs into a temporary in-memory store. Expect **576 matches** and zero unmatched rows.

```sh
data=server/dataloaders/example_data/iex_20261103
smoke_dir=$(mktemp -d /tmp/iex-smoke.XXXXXX)
python3 server/src/validate_iex_trades.py "$data/aapl_1000_1005_trd.csv" \
  --lite-prl "$data/aapl_1000_1005_prl.csv" --start 10:00 --end 10:05 \
  --output "$smoke_dir/aapl_smoke.png" --results "$smoke_dir/aapl_smoke.json"
```

## Repeat on licensed OneTick

After the query guide's licensed setup and full-day load, run the validator from `/vagrant` using the same Python interpreter and configuration as the query examples. With both SQLite options omitted, the script reads tick type `T` for `IEX::AAPL` through `onetick.query`. Use separate filenames for the licensed artifacts so both runs remain available for comparison. [Licensed setup and queries](ONETICK_QUERY_EXAMPLES.md#run-on-licensed-onetick)

```sh
output_dir=$(mktemp -d /tmp/iex-onetick.XXXXXX)
python3 src/validate_iex_trades.py \
  dataloaders/example_data/iex_20261103/20261103_trd.csv.gz \
  --clock capture --start 10:00 --end 10:15 \
  --output "$output_dir/iex_aapl_20261103_onetick.png" \
  --results "$output_dir/iex_aapl_20261103_onetick.json"
```

The licensed comparison also requires `TRADE_ID` from the loader field map to match. With `time_index=0`, primary time and `COLLECTION_TIME` should agree, and primary time should be about 37 seconds ahead of `SEND_TIME`. The validator prints the median offsets when those fields are returned. For a load configured with `time_index=1` use `--clock send`. For `time_index=3` use `--clock event`. Those options select the matching CSV column without shifting timestamps. [Loader format](../server/dataloaders/format.cfg) · [Field map](../server/dataloaders/generic)

The expected licensed result is **1,745 matches**, zero unmatched rows, and the same window totals. Save the licensed plot, JSON, and console output with the runtime details in the handoff. [OneTick handoff and gaps](ONETICK_WEEK4_HANDOFF.md)
