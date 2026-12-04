# W3 — OneTick loader prep (Asher, stations 2–3)

OneTick load + query-back, **built ahead of license access** so it's a one-command
run the day OneTick is up. Everything here that can run without a license already
runs and is tested; the OneTick-only steps are ready and documented.

## What's here
| File | Role | Runs now? |
|---|---|---|
| `generic` | ASCII-loader field map for our CSVs (T + PRL tick types) | n/a (config) |
| `format.cfg` | loader config (delimiter, symbol/time columns → `generic`) | n/a (config) |
| `example_locator.server` | IEX database definition for the OneTick locator | n/a (config) |
| `load_iex.sh` | loads a day's `trd` + `prl` CSVs into OneTick | needs OneTick |
| `query_back.py` | queries ticks back, reconstructs the book (`ObSnapshotFlat`), reconciles vs our `order_book.py` | source side runs now; OneTick side needs license |
| `tests/test_format_schema.py` | asserts the format map matches the current CSV schema | ✅ runs now |

## The bug this prep caught
The `generic` PRL block was **stale**: its column indices were written for the
pre-`Message ID` layout. When the `Message ID` column was added (parser fix E1),
every PRL data column shifted by one, so the old map read Price from the Symbol
column, Size from Price, etc. — PRL loading would have silently misparsed the day
OneTick came up. Fixed, and `test_format_schema.py` now pins every `get N` to the
right column so it can't drift again. (The TRD block was already correct.)

## Run it once OneTick is up
```bash
# 1. install OneTick server + onetickdb.zip license, create the IEX db
export INSTALL_DIR=/vagrant/OMD
export ONE_TICK_CONFIG=$INSTALL_DIR/client_data/config/one_tick_config.txt
#    add the <db ID="IEX" ...> block from example_locator.server to locator.server

# 2. load a day (defaults to the bundled AAPL sample; pass a date + dir for a full day)
./load_iex.sh 20261103 /path/to/parsed

# 3. query back + validate OneTick's book against ours
python3 query_back.py 20261103 AAPL
```
`query_back.py` reconciles OneTick's `ObSnapshotFlat` top-of-book against the book
`backtester/order_book.py` builds from the same source CSV — the OneTick analogue
of the SS feed-replay's lossless check. 0 mismatches = load + query-back verified.

## Forward compatibility
`query_back.py`'s OneTick query is the same producer the **SS feed path** needs:
swap `tools/ss_feed.py`'s CSV source for this OneTick query and the text-tick FIFO
feeds live from OneTick instead of CSVs — exactly "what any OneTick→SS connector
does internally," no custom adapter. So this prep closes W3 *and* wires the W-later
SS stretch.

## Status
- ✅ Format fixed + schema test passing; source-side book reconstruction runs today.
- ⏳ Load + query-back execution pending the OneTick license (blocked on access, not on us).
