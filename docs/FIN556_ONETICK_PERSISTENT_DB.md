# FIN556 / IE 421 — OneTick Persistent Database: Design, Validation & Layout Recommendations

*Final-report section. Work performed on the FIN556 lab VM (`fin556btvmcli`) against the
licensed OneTick server the professor installed Dec 17 2026. All results below were produced
and verified on the VM on 2026-12-19 (UTC).*

---

## 1. What this is

A **persistent, queryable OneTick database** (`market-db`) that ingests the three lab feeds
through the team's parser pipeline, verifies them against OneTick on load, and exposes a
simple CLI for single-symbol, date-range queries. It is the backbone of the professor's goal:
*pick a timeline + ticker(s) + venue and query/backtest.*

### End-to-end pipeline
```
raw PCAP  →  Evan's parser  →  normalized CSV  →  OneTick ASCII loader (ascii_loader_daily.exe)
          →  OneTick database  →  verify (tickdb_query) + backtest strategy + offline replay demo
```
Three feeds, one pattern:
- **IEX**  — `iex_parser_mt.cpp` (EvanCarl, commit 09a7688, multithreaded)
- **NASDAQ** — ITCH parser (Evan PR 37)
- **CME**  — MDP 3.0 parser (Evan PR 37), channel-310 filtered (ES futures)

---

## 2. Database layout

`market-db` publishes **two logical OneTick databases**, following the OneTick manual's own
recommendations (see §5):

| Logical DB | Symbols (venue-qualified) | Tick types |
|---|---|---|
| `EQUITIES` | `IEX_AAPL`, `NASDAQ_AAPL` | `BBO` (top of book), trades |
| `FUTURES`  | `ESM5` (CME, SecurityID 4916) | `T` (trades), `CME_LEVELS` (ranked book) |

- **Venue separation:** IEX and NASDAQ are kept as *independent* venue-qualified symbols inside
  one `EQUITIES` DB — never merged by ticker. (Verified: same timestamp, different books — §4.)
- **Futures** are a separate DB and **exclude options**.
- Each build loads into a fresh directory, verifies, then **atomically** flips
  `market-db/current` → the new version and writes `catalog.json` (provenance: source dirs,
  content hashes for idempotent rebuilds, counts, venue).

### Location & storage
Everything lives under `/student_work/astew24/market-db/` on the lab's NFS share
(`28T, ~673 GB free`). Nothing is written to the VM root/home (`/`, only ~2 GB free) — temp
normalized CSVs use `TMPDIR` on the share and are cleaned up after each load.

---

## 3. Accessing / querying the database

First, in any fresh terminal, acquire the `onetick` group (this is what grants read access to
the license on the NFS mount — see §6):
```bash
newgrp onetick
cd /student_work/astew24
```
Then:
```bash
# What's in the catalog
python3 market-db.pyz list

# Single-symbol, date-range queries (timestamps are UTC: 14:00:00 UTC = 10:00 ET)
python3 market-db.pyz query EQUITIES::IEX_AAPL    BBO 20250430140000 20250430140005
python3 market-db.pyz query EQUITIES::NASDAQ_AAPL BBO 20250430140000 20250430140005
python3 market-db.pyz query FUTURES::ESM5         T   20250430140000 20250430140001
```
This is the "query another user / next semester's students can run" deliverable.

---

## 4. Validation results (verified 2026-12-19)

### Build / load verification (per symbol, read back from OneTick)
```
PASS IEX_AAPL    300        (14242 trades,  981429 levels)
PASS NASDAQ_AAPL 300        (41778 trades, 1703694 levels)
PASS ESM5        66965      (Verified 5536 T, Verified 74016 CME_LEVELS)
Published /student_work/astew24/market-db/version-j3m_bz9m
```
The `300` is OneTick native best-quote snapshots reconstructed and matched per equity venue;
ESM5 reports the CME replay quote count. `catalog.json` records source dirs + SHA-256 hashes
so re-runs are idempotent (matching keys skip, conflicts reject).

### Query results — `EQUITIES::IEX_AAPL` vs `EQUITIES::NASDAQ_AAPL` (BBO, Apr 30 2025)
Same symbol, same seconds, **independent venue books** — this is the proof of correct venue
separation:

| Time (ET) | IEX bid / ask | NASDAQ bid / ask |
|---|---|---|
| 10:00:03 | 207.06 / 207.10 | 207.23 / 207.32 |
| 10:00:04 | 206.92 / 207.05 | 207.37 / 207.47 |
| 10:00:05 | 207.01 / 207.05 | 207.25 / 207.33 |

### Query result — `FUTURES::ESM5` (trades, Apr 30 2025)
ES futures ~5458.25 pts, with aggressor side, SecurityID 4916, and report sequence preserved:
```
...140000.962  5458.25  SELL_AGGRESSOR  secID 4916  RPT_SEQ 271039525
...140000.962  5458.50  BUY_AGGRESSOR   secID 4916  RPT_SEQ 271039527
```

---

## 5. OneTick layout recommendations (professor's question)

> *"Check OneTick documentation for its recommended layout. Explain whether partitioning,
> indexing or sharding makes single-symbol date-range queries efficient."*

Grounded in the installed OneTick docs on the VM
(`$OT/docs/{dbstructure,db_storage_manager,datamodeling}.html`,
`$OT = /onetick/Linux64bit/one_market_data/one_tick`):

1. **Identity & venue separation** — a stream is `database::symbol-ticktype` (e.g.
   `TAQ::MSFT-TRD`). The manual's documented practice for venues:
   *"Create a separate series for each market center by augmenting the symbol with the exchange
   name (for example, IBM.N instead of IBM). The composite stream can then be obtained by
   merging (using MERGE) the relevant individual series."* → **our `IEX_AAPL` / `NASDAQ_AAPL`
   is the textbook pattern**; a merged composite is available on demand via `MERGE`.

2. **Date partitioning is native and is the main efficiency driver** — archives are
   `ARCHIVE_DURATION="day"`; *"data for every day (as defined by the data partitioning method)
   starts from an empty state tick."* A single-symbol date-range query **only opens the
   day-archives within the range**, never the whole history.

3. **"Indexing" = state ticks + interim book snapshots** — rather than user-managed secondary
   indexes, OneTick loaders *"save the state … periodically, simply by injecting ticks"*
   (**state ticks**) and insert **interim book snapshots** per time series. A point-in-time /
   range query seeks to the nearest prior snapshot and rolls forward instead of replaying the
   whole day. No manual indexing is required.

4. **Sharding / tiering is for scale** — the **locator** maps `database → physical locations`;
   `<LOCATIONS>` map date ranges (`START_TIME`→`END_TIME`) onto different disks, and
   `<STORAGE_GROUP>` / `<DISK ... THRESHOLD>` auto-rebalance across disks (old copies kept
   ≥ 24 h so long-running queries don't fail). This is how you grow across disks/servers; it is
   not needed for correctness on a single machine.

**Recommendation (matches what we built):** one day-partitioned `EQUITIES` DB with
venue-augmented symbols (independent books, `MERGE` for composite), one `FUTURES` DB excluding
options, tiered across disks via the locator as data volume grows.

---

## 6. Permission workaround (for the report + reproducibility)

The OneTick storage is NFS-mounted with **root squash**, so `root` cannot `chmod` the license
files. Two steps were needed:
1. The professor set the license readable to the `onetick` group:
   `sudo -u onetick chmod 640 /onetick/client_data/config/license.dat` and
   `.../license_repository/global`.
2. Each student runs **`newgrp onetick`** in a fresh shell *before* querying — this changes the
   process's primary GID to `onetick`, which is what actually lets the (640 `onetick:onetick`)
   license open. A supplementary group membership alone was not sufficient on the NFS mount.

No `sudo`, no edits to shared configs, and no changes to the installed server were required for
querying or for building the private `market-db` under `/student_work/astew24`.

---

## 7. Status & remaining work

- ✅ All three feeds load into OneTick and verify.
- ✅ Persistent `EQUITIES` + `FUTURES` DB published and query-validated for **Apr 30 2025**.
- 🔄 **Multi-day:** a background `pilot` load is adding **4 more IEX days** (Apr 28, 29, May 1,
  May 2 2025) so multi-day single-symbol date-range queries can be demonstrated. *(Update counts
  here when it completes.)*
- ⏳ Shared, group-readable deployment location + cross-user (second account) verification —
  to coordinate with the professor.
- ⏳ Native OneTick CME PCAP loader (`load_cme_mdp_pcap_daily.pl`) — blocked on a dated
  `secdef.dat.gz` / matching SBE IR template; kept separate from the working parser→ASCII path.
- ⏳ Unified single-command CLI (timeline + ticker(s) + venue + custom strategy) — the pieces
  exist; this is the remaining integration.
