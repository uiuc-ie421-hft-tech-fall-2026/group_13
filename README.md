# IE421 / FIN556 HFT — Group 13: OneTick & Strategy Studio Integration

An end-to-end high-frequency market-data pipeline: parse exchange PCAP captures,
load them into a licensed **OneTick** historical database, verify the load is
byte-exact, and backtest market-making strategies against the stored book — all
driven from a single command.

> **Fork note.** This repository is forked from the Fall 2024 IE421 `group_02`
> project (upstream: `gitlab.engr.illinois.edu/.../group_02_project`). Their
> Strategy Studio server scaffolding and parser exploration remain as a
> foundation; everything described below under "What this group built" is
> **Group 13's** work (see Credits).

---

## What this group built

| Deliverable | What it does | Status |
|---|---|---|
| **OneTick pipeline** (`onetick_pipeline/`) | PCAP → OneTick archive → byte-exact verify → backtest → aggregate, in one command | ✅ working on the FIN556 VM |
| **Persistent OneTick DB** | `EQUITIES` (IEX + NASDAQ AAPL, **venue-separated** order books) and `FUTURES` (CME `ESM5`, options excluded), multi-day, live-queryable | ✅ validated |
| **Binary loader** (`binary_db_loader.cpp`) | Loads OneTick via the C++ `ArchiveLoader` (`submit_tick`), bypassing the ASCII loader — the professor's "skip ASCII" ask | ✅ validated |
| **Parser→binary** | NASDAQ parser emits packed binary rows (`--binary`), read straight into memory — **no CSV stringify anywhere** between parser and DB | ✅ validated |
| **Pluggable strategies** | Import your own backtest engine with `--strategy-file` | ✅ |
| Strategy Studio harness, virtual-feed FS, backtester | SS-side integration inherited + extended | see `strategystudio/`, `backtester/`, `tools/` |

The load is checked by a strict `verify()` that queries OneTick back and compares
every field against the parser output byte-for-byte, plus native order-book
snapshots — so "it loaded" always means "it loaded identically."

---

## Running the pipeline

> OneTick is **licensed only on the FIN556 VM** (`fin556btvmcli`). The pipeline
> runs there; raw PCAP captures and the built databases live under
> `/student_work/<user>` on the VM, **not** in this repo (they are multi-GB).

Build the self-contained runner, then drive it:

```bash
# build (from onetick_pipeline/)
python3 build_market.py            # -> output/market.pyz

# one command: parse -> OneTick load -> verify -> backtest -> aggregate
python3 market.pyz run --timeline 20250428 --tickers AAPL --venue NASDAQ

# multi-day / multi-ticker, a week at a time
python3 market.pyz run --timeline 20250428-20250502 --tickers AAPL,MSFT --venue IEX

# the professor's no-ASCII binary load
python3 market.pyz run --timeline 20250428 --tickers AAPL --venue NASDAQ --binary-load

# bring your own strategy
python3 market.pyz run --timeline 20250430 --tickers AAPL --venue NASDAQ \
        --strategy-file my_strategy.py
```

**Custom strategies:** supply a Python file defining
`STRATEGIES = [(name, EngineClass), ...]` (or a single `STRATEGY = EngineClass`);
the easiest path is subclassing the shipped `engine.Engine`. See
[`onetick_pipeline/STRATEGY_GUIDE.md`](onetick_pipeline/STRATEGY_GUIDE.md) and
[`onetick_pipeline/example_strategy.py`](onetick_pipeline/example_strategy.py).

**Querying the persistent DB** (read-only, from the VM; `newgrp onetick` first):

```bash
python3 market-db.pyz list
python3 market-db.pyz query EQUITIES::IEX_AAPL    BBO 20250428140000 20250428140005
python3 market-db.pyz query EQUITIES::NASDAQ_AAPL BBO <start> <end>
python3 market-db.pyz query FUTURES::ESM5         T   20250430140000 20250430140001
```
Timestamps are UTC `YYYYMMDDHHMMSS` (14:00:00 UTC = 10:00 ET).

---

## Repository layout

```
onetick_pipeline/      OneTick market-data pipeline (this group's core work)
  session.py           per-day runner: parse -> load -> verify -> backtest
  market.py            run orchestrator over a timeline x tickers
  exchanges.py         NASDAQ/CME PCAP decode + normalize
  feed.py book.py vm.py reports.py   session contract, book replay, OneTick I/O, reports
  binary_db_loader.cpp OneTick ArchiveLoader (binary submit_tick)
  pr37/                NASDAQ ITCH + CME multithreaded parsers (--binary mode)
  build_market.py      builds market.pyz
  test_*.py            pipeline tests

server/                Strategy Studio server + OneTick dataloaders
  dataloaders/         loaders, format configs, FIN556 run scripts
  parsers/             IEX / CME market-data parsers
backtester/            backtest tooling
strategystudio/        Strategy Studio python harness
tools/                 feed / SS utilities
docs/                  design notes, runbooks
KNOWN_ISSUES.md        running log of issues + lane notes
```

### Build dependencies (outside this repo)

`build_market.py` also pulls the IEX parser + `utils/logger` from this repo's
`server/`, and the backtest engine (`engine`, `config`, `order_book`, `strategy`,
`profit_target_extension`) from a separate competition working tree. The pipeline
code here is version-controlled for reference; a full build on the VM needs those
sources present.

---

## Credits

**Group 13** — **Asher Stewart** (`ast3wart`), **Evan** (`EvanCarl`), **Will**
(`landewill`), and **Xinning** (`Humphrey-007`). Built on the Fall 2024 IE421
`group_02` project. Course: IE421 / FIN556 High-Frequency Trading, University of
Illinois.
