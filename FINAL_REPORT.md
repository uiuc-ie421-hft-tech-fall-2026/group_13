# OneTick Market Data Pipeline, Parse, Load, Verify, Backtest

*Loading market data from multiple venues into OneTick and backtesting against the reconstructed order book*

**Asher Stewart (`ast3wart`), Evan Carl (`EvanCarl`), Will Lande (`landewill`), Xinning Wu (`Humphrey-007`)**

IE 421 Fall 2026, Group 13

***

## Abstract

We built a pipeline that takes a raw market data capture, loads it into a licensed **OneTick** tick database, proves the load is correct, and backtests a trading strategy against the reconstructed order book, end to end, from one command. Raw IEX, NASDAQ ITCH, and CME captures are parsed by multithreaded C++ parsers, normalized into trades and price level book updates, and written to a persistent on disk OneTick archive. Every load is checked **byte exact** by querying the data back out and comparing it, row for row, to the source. On NASDAQ AAPL for 2025-04-28 the loader verified **1,285,039 rows and 300 order book snapshots** (about 2.57 M ticks). We then added a **direct binary loader** that has the parser write a packed binary record straight into the OneTick archive, removing the intermediate text conversion from the path, and proved it reproduces the text path's result bit for bit. Backtesting the market maker strategy on IEX AAPL for 2026-11-03, the baseline quoter lost **$28.67** while a profit target variant on the same book made **$9.87**, both passing their accounting self checks. The pipeline establishes correct, verifiable OneTick loading and a working backtest loop. Broader coverage across more days and larger strategy studies remain open.

## Contributions

* A one command pipeline that parses a raw capture, loads it into OneTick, verifies the load, and backtests against the reconstructed book.
* Byte exact load verification, carried out by querying the data back out of OneTick and comparing it row for row to the source.
* A direct binary loader that writes packed records straight into the archive, proven to reproduce the text path bit for bit.
* A persistent OneTick database with order books separated by venue, IEX and NASDAQ equities and ES futures, plus a query interface over it.
* A pluggable backtest harness with accounting self checks, demonstrated on a baseline and a profit target strategy running on the identical book.

## 1. Motivation

OneTick integration was something that Professor Lariviere wanted done this semester, and it turned out to be something all of us genuinely wanted to work on. A market data pipeline sits at the intersection of several things we cared about. It is real systems engineering, multithreaded C++ parsing, careful memory layout, byte offset based merging, and a loader that writes packed binary records straight into a tick database. It has clear data visualization potential, reconstructed order books, inventory and P&L curves, and feed replay you can actually watch. And it is practical. Tick databases and market data pipelines are infrastructure that fintech and trading firms rely on every day, so the work maps directly onto how the industry stores and queries market data.

## 2. Technical Details

**Parse:** Multithreaded C++ parsers decode **IEX**, **NASDAQ ITCH**, and **CME** captures into two normalized streams, trades and price level (book) updates. Parser workers format rows into per shard buffers tracked by byte offset, and mergers copy row slices by offset without inspecting their contents. Because merging is format agnostic, the same parser can emit either text rows or a packed binary record (used by the binary loader below) without changing the shared merge path.

**Load:** The normalized streams are written into a **persistent, on disk OneTick archive**. Equities are stored as **order books separated by venue**. `EQUITIES::IEX_AAPL` and `EQUITIES::NASDAQ_AAPL` are distinct databases, so the same symbol's book on two venues never mixes. Futures load under `FUTURES`, such as the ES contract `ESM5`. The builder (`market-db.pyz`) exposes a query interface over the archive for best bid and offer, trades, and depth snapshots.

**Verify:** After each load the pipeline queries the data back out of OneTick and compares it, row for row, to the source rows it submitted. A load only passes if the reconstructed rows and a set of order book snapshots match **byte for byte**. This round trip is what lets us state load correctness as a measured fact rather than an assumption.

**Direct binary loader:** The default path converts each tick to a line of text, writes it to disk, and bulk loads that text into OneTick. The data is already structured in memory inside the parser, so that text conversion and the re-read that follows it are pure overhead. The optimized path removes them. The parser hands a packed binary record directly to a C++ `ArchiveLoader`, which writes it into the archive with no intermediate file. Both paths are held to the same byte exact verification, so the binary path is proven to change *speed, not results*.

**Backtest:** A lightweight harness replays the **verified** book and trade events through a strategy engine over a fixed intraday window, simulating order fills and FIFO P&L and running accounting self checks (shares in equals shares out, inventory flat at close, realized P&L reconciles) on every run. Strategies plug in without touching the pipeline. A Python file defining `STRATEGIES = [(name, EngineClass), ...]` is passed with `--strategy-file`, and the recommended path subclasses the shipped engine so the proven fill and P&L model stays intact. See `onetick_pipeline/STRATEGY_GUIDE.md` and `onetick_pipeline/example_strategy.py`.

## 3. Architecture Diagrams

```text
          raw capture (IEX, NASDAQ ITCH, CME)
                        |
                        v
               multithreaded parser
                 |                  |
             text rows        packed binary records
                 |                  |
                 v                  v
            text loader      ArchiveLoader (submit_tick)
                 |                  |
                 v                  v
                OneTick archive (persistent, on disk)
       EQUITIES IEX_AAPL,  EQUITIES NASDAQ_AAPL,  FUTURES ESM5
                        |
                        v
         query back, then BYTE EXACT VERIFY (reconstructed == source)
                        |
                        v
                 replay verified events
                        |
                        v
      backtest, fills, FIFO P&L, accounting checks, aggregated results
```

*Figure 1. The pipeline. Both loader paths converge on the same OneTick archive and the same byte exact verification gate. Nothing proceeds to the backtest until the load is proven faithful.*

```text
 DEFAULT (TEXT) PATH            OPTIMIZED (BINARY) PATH
 parser, text rows              parser, packed records
   then text file on disk         then ArchiveLoader
   then bulk text load            then write into archive
   then OneTick archive           then OneTick archive
          \_________ same byte exact verify ________/
```

*Figure 2. The binary loader removes the text write and the reread that follows it. Both paths must pass the identical verification, which is how parity is proven.*

## 4. Results

The pipeline was exercised on real captures at each stage. Record counts below come from the runs named in each row.

| What was measured | Result |
| --- | --- |
| Byte exact load verification, NASDAQ AAPL **2025-04-28** | **1,285,039 rows and 300 book snapshots** verified. About **2.57 M** ticks loaded (trades, levels, book) |
| Binary vs. text loader parity | Binary path reproduces the text path's reconstructed rows and backtest P&L **identically**. Speed differs, results do not |
| Persistent DB coverage | IEX AAPL **full week Apr 28 to May 2, 2025**. NASDAQ AAPL and ES (`ESM5`) **Apr 30, 2025**. Books separated by venue |
| Backtest, baseline market maker, IEX AAPL **2026-11-03** | 50,584 events replayed. **Net loss of $28.67**. 17 fills. Inventory flat at close. Hit the $25 loss limit (halt) |
| Backtest, profit target variant, same day and book | **Net profit of $9.87**. 4 fills. Flattened at 10:03:15 ET. No halt, same book, different exit rule |
| Trade validation, IEX AAPL 2026-11-03 | OneTick query results reconciled against known reference trades (see Figure 5) |

*Source. `backtester/results/replay/baseline/summary.json`, `backtester/results/replay/profit_target/summary.json`, `backtester/results/replay/comparison.json`, and `backtester/results/replay/order_book_checks.json`.*

The strategy comparison is the clearest single result. **On the identical reconstructed order book, a profit target exit turned the baseline quoter's loss of $28.67 into a profit of $9.87**, exactly the kind of apples to apples comparison the verified load discipline exists to make trustworthy.

![Baseline market maker P&L and inventory, IEX AAPL 2026-11-03](backtester/results/replay/baseline/backtest_AAPL_20261103.png)

*Figure 3. Baseline quoter. Inventory runs to 67 shares short and the strategy trips the $25 loss limit, ending at a net loss of $28.67.*

*Source. `backtester/results/replay/baseline/summary.json`.*

![Profit target variant P&L and inventory, IEX AAPL 2026-11-03](backtester/results/replay/profit_target/backtest_AAPL_20261103.png)

*Figure 4. Profit target variant on the same book. It takes profit and flattens early (10:03:15 ET), ending at a net profit of $9.87 with four fills.*

*Source. `backtester/results/replay/profit_target/summary.json`.*

![OneTick trade query reconciled against reference trades, IEX AAPL 2026-11-03](docs/iex_aapl_20261103_trade_validation.png)

*Figure 5. Validation. Trades queried back from OneTick are compared against known reference trades for the day, confirming the loaded data matches ground truth.*

*Source. `docs/iex_aapl_20261103_trade_validation.png`.*

## 5. Reproduction

On the VM, sudo to your account, then set up the shell.

```bash
newgrp onetick
cd /student_work/astew24
export TMPDIR=/student_work/astew24
```

Then run the pipeline. One command parses, loads into OneTick, verifies, and backtests.

```bash
python3 market.pyz run --timeline [YYYYMMDD] --tickers [ticker] --venue [venue] --strategy [strategy]
```

For example.

```bash
python3 market.pyz run --timeline 20250430 --tickers AAPL --venue NASDAQ --strategy group13
```

`group13` is the built-in market maker strategy, baseline and profit target. It is also the default, so `--strategy` can be left off.

That timeline is just one day. For an actual span of time, `--timeline` follows this format.

```
YYYYMMDD    week:YYYYMMDD    month:YYYYMM    YYYYMMDD-YYYYMMDD
```

A few more examples.

```bash
# direct binary load, skips the intermediate text conversion
python3 market.pyz run --timeline week:20250428 --tickers AAPL --venue NASDAQ --binary-load

# query the persistent database directly
market-db.pyz query EQUITIES::IEX_AAPL BBO 20250428140000 20250428140003

# backtest your own strategy
python3 market.pyz run --timeline 20250430 --tickers AAPL --venue NASDAQ --strategy-file my_strategy.py
```

See `README.md` and `onetick_pipeline/STRATEGY_GUIDE.md` for the full interface.

## 6. Conclusion and Future Work

The project establishes a **verifiable** OneTick loading pipeline, correctness proven by byte exact query back rather than assumed, plus a direct binary load path proven to match it, a persistent database separated by venue, and a working backtest loop that produced a clean apples to apples strategy comparison. The results above are single configuration observations rather than a broad study.

Open items we would pursue next.

* **Broaden coverage.** NASDAQ and ES are loaded for a single day (Apr 30, 2025) against IEX's full week. Extending both to the same span of days would make the work across venues uniform.
* **Quantify the loader speedup.** We proved the binary path is *correct*. The natural follow up is to measure how much faster it is than the text path on loads of many gigabytes.
* **Larger strategy studies.** The backtest harness is ready for parameter sweeps and additional strategies via `--strategy-file`. The two variant comparison here is a starting point, not a conclusion.

## 7. Teammate Division

**Asher Stewart**
* *Overview.* The OneTick integration, end to end. The persistent, on disk tick database with venue separated order books and the query interface over it, the byte exact verification that proves each load row for row against the source, the direct binary loader that writes packed records straight into the archive through a C++ ArchiveLoader along with the parser path that emits those records with no intermediate text file, the backtest harness with its fill model, FIFO P&L, and accounting self checks, and the unified run command that ties parse, load, verify, and backtest into one invocation across every day, ticker, and venue. And the Unreal TapeDeck visualization.
* *Input.* Normalized trade and book update streams from the parsers, plus raw captures for the ingestion path.
* *Output.* A verified, queryable OneTick database, aggregated backtest results, and the TapeDeck visualization of the replayed market.

**Evan Carl**
* *Overview.* Multithreaded C++ parsers that decode raw NASDAQ ITCH and CME captures into normalized trade and book update rows. Worker threads format rows into per shard buffers tracked by byte offset, so merging is a format agnostic copy rather than a second parse, and the parsers ship with throughput benchmarks across exchanges.
* *Input.* Raw CME and NASDAQ ITCH captures.
* *Output.* Normalized trade and book update rows (text or packed binary) for the loader.

**Will Lande**
* *Overview.* A reusable Python query library over the loaded OneTick data, with worked example queries and a written guide. Used it to validate the load against known reference trades, reconciling OneTick output to ground truth and producing the comparison plots behind the validation figure.
* *Input.* Loaded IEX data and reference trades.
* *Output.* Reusable query functions and a validation report with comparison plots.

**Xinning Wu**
* *Overview.* The market making strategy at the center of the backtests, specified and prototyped from scratch. Fair value from the mid plus a multi level order book imbalance, inventory aware quoting, and requote and cutoff rules, in a baseline version and a profit target extension.
* *Input.* Replayed, verified book and trade events.
* *Output.* A strategy engine (baseline and profit target variants) and backtest P&L.

## 8. Repository Map

```text
group_13/
  onetick_pipeline/       OneTick load, verify, binary loader, backtest, run command
    market.py             unified run command (parse, load, verify, backtest)
    build_persistent.py   persistent venue separated database builder
    binary_db_loader.cpp  direct binary loader (ArchiveLoader, submit_tick)
    book.py, feed.py      order book reconstruction and tick feed
    example_strategy.py   worked example strategy
    STRATEGY_GUIDE.md     how to plug in a strategy
  server/parsers/         multithreaded C++ parsers
    IEX, NASDAQ_ITCH, CME, NYSE, universal
  backtester/             lightweight backtest harness and stored results
    results/replay/       backtest result runs (baseline, profit target, restarts)
  tools/                  feed replay and validation tools
  docs/                   validation plots and notes
  strategystudio/         inherited scaffolding, not part of this project's work
```

| Artifact | Purpose |
| --- | --- |
| `onetick_pipeline/market.py` | Unified run command. One invocation parses, loads, verifies, and backtests. |
| `onetick_pipeline/build_persistent.py` | Builds the persistent OneTick database with books separated by venue. |
| `onetick_pipeline/binary_db_loader.cpp` | Direct binary loader. Writes packed records into the archive through `ArchiveLoader`. |
| `onetick_pipeline/STRATEGY_GUIDE.md` | How to add a strategy through `--strategy-file`. |
| `server/parsers/` | Multithreaded C++ parsers for IEX, NASDAQ ITCH, and CME. |
| `backtester/` | Lightweight backtest harness with accounting self checks. |
| `backtester/results/replay/` | Stored backtest runs with their summary files. |
| `docs/` | Validation plots and supporting notes. |

## Appendix. Additional figures

### A1. Backtester P&L, IEX AAPL 2026-11-03
![Backtester P&L](backtester/results/backtest_AAPL_20261103.png)

### A2. Text tick feed replay, IEX AAPL 2026-11-03
![Feed replay](tools/results/ss_feed_replay_AAPL_20261103.png)

### A3. Profit target restart variants (10:20 and 10:30 ET reentry)
![Restart 10:20](backtester/results/replay/restart_10_20/backtest_AAPL_20261103.png)
![Restart 10:30](backtester/results/replay/restart_10_30/backtest_AAPL_20261103.png)

*Source. `backtester/results/replay/restart_10_20/summary.json` and `backtester/results/replay/restart_10_30/summary.json`.*

***

*OneTick ran on the FIN556 VM. And of course, a big thank you to Professor David Lariviere for the infrastructure and guidance, this project could not have been done without him!*
