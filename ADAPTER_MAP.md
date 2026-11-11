# Adapter Map: Parsed CSV → OneTick → Strategy Studio

*Group 13 · IEX AAPL, 2026-11-03 · sources: the config and loader files only (not the parser code) · nothing below has run end to end yet*

```
 parsed CSVs ──[Hop 1: OneTick ASCII loader]──▶ OneTick DB "IEX" ──[Hop 2: Strategy Studio's OneTick reader]──▶ strategy callbacks
 (our files)          (configured by us)          (T and PRL ticks)       (closed source, inside Strategy Studio)
```

## Hop 1: parsed CSV → OneTick

| | |
|---|---|
| **In** | Two comma-separated files with a header row, e.g. `20261103_trd.csv` (10 columns) and `20261103_prl.csv` (11 columns). Times are nanoseconds since 1970. |
| **Out** | Ticks stored in the OneTick database `IEX`, one stream per symbol (`IEX::AAPL`), of tick type **T** (trade) or **PRL** (price level). |
| **Tool** | `ascii_loader_daily.exe`, OneTick's text loader, run by `server/parsers/IEX/src/load.py`, which `download_parse_load.sh` calls |
| **Configured by** | `server/dataloaders/format.cfg`: which column is the symbol (`symbol_index=5`) and which is the tick time (`time_index=0`), in nanoseconds (`%N`), UTC. `server/dataloaders/generic`: which columns become which OneTick fields. The database definition goes in `locator.server` (template: `server/dataloaders/example_locator.server`, `TICK_TIMESTAMP_TYPE="NANOS"`). The format file the IEX script actually passes comes from `FORMAT_FILE` in `server/.env` (not reviewed). |
| **Field mapping (T)** | col 0 → `COLLECTION_TIME`, col 1 → `SEND_TIME`, col 6 → `SIZE`, col 7 → `PRICE`, col 8 → `TRADE_ID`. A row counts as `T` if column 4 says `T`. |
| **Gaps** | **There is no working PRL definition.** It's commented out, and the draft's column numbers are one off from our CSV (it reads tick type from col 3, not 4; price from 5, not 6). Its buy/sell flag reads the event-flag column (9) instead of the side column (10). **IEX's own event time (col 3) is never loaded.** Sale conditions are dropped. |

## Hop 2: OneTick → Strategy Studio

> **This conversion is not in our repo.** It happens inside Strategy Studio's own **closed-source** OneTick reader. We can only switch it on and point it at a database; we can't read or change how it turns ticks into events.

| | |
|---|---|
| **In** | OneTick ticks of types `T` and `PRL` from database `IEX`, for the symbols and dates a backtest asks for |
| **Out** | Events passed to a strategy's callbacks, e.g. `OnTrade` for trades and `OnDepth` / `OnQuote` for the book (our guess at the mapping) |
| **Configured by** | `strategystudio/backup_files/backtester_config.txt`: `BACKTEST_SOURCE=OneTick`, `ONE_TICK_TABLE_NAME=IEX`, `ONE_TICK_TICK_TYPES=T,PRL`, and `ONE_TICK_CONFIG_DIR` (points at the OneTick client config). The connection itself: `strategystudio/OMD/client_data/config/one_tick_config.txt` (server `localhost:40001`) and `locator.remote_client`. Symbols and dates: the strategy's Makefile in the OneTickSSTest repo (**not in our repo**). |

## Not verified yet (check during the first replay)

1. **Which timestamp becomes the tick time.** `format.cfg` says column 0, the packet *capture* time. In our file that clock runs **37 s ahead** of IEX's clock, so the open would appear at 09:30:37. Switching to col 3 (IEX event time) or col 1 (send time) looks right but hasn't been tested. We also don't know which OneTick field Strategy Studio treats as the event time.
2. **How ties are ordered.** Many ticks share a timestamp (16,051 PRL rows match the previous row's capture time). It's unknown whether OneTick keeps file order for ties, and how Strategy Studio orders a trade and a book update that share a timestamp.
3. **Whether Strategy Studio waits for the last piece of a split book update.** IEX sends some book changes in several pieces. Event flag `0` means "more pieces coming," `1` means "done" (16,029 rows are `0`). Unknown whether Strategy Studio's reader holds events until the `1` arrives, or shows a half-updated book. The flag isn't even loaded yet, because the PRL definition is missing.
4. **Whether Strategy Studio needs AAPL defined in its instrument database.** `strategystudio/db/reference.db` has 0 instruments.
