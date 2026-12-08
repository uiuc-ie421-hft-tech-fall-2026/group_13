# OneTick-lite — local tick-store stand-in

**Why this exists.** The W3 pipeline loads parsed IEX ticks into **OneTick**, queries
the order book back out, and proves the round-trip is lossless (`query_back.py`).
Access to the real OneTick server + license is currently **blocked by the instructor**
(the posted license is a dead 2022 node-locked file; a working VM is pending the
instructor's medical leave — see `ONETICK_RUNBOOK.md`). Rather than wait, this is a
**local store that fills the same station** so the team stays unblocked.

**What it is.** `onetick_lite.py` — a dependency-free tick store built on **SQLite**
(ships with Python; no install, no license, no server). It:

1. **Ingests** the exact same `*_trd.csv` / `*_prl.csv` loader files that
   `load_iex.sh` feeds OneTick.
2. **Serves the same two queries** `query_back.py` needs, with the same row shape:
   - `query_trades(con, symbol, start, end)`
   - `query_book_snapshots(con, symbol, start, end, bucket_interval, levels)`
     → `TIMESTAMP, BID_PRICE1, BID_SIZE1, ASK_PRICE1, ASK_SIZE1`
3. Reconstructs the L2 book **with SQL inside the store** (an as-of "latest event
   per price level up to time *T*" query), independently of
   `backtester/order_book.py`.

**What it proves.** `query_back.py` reconciles the store's book against our own
`order_book.py` reference at every snapshot. A match means the data survived the
load into the store and the store's query rebuilds the identical book — the **same
lossless-equivalence proof the OneTick path gives**, against a local engine instead
of OneTick's `ObSnapshotFlat`.

```
AAPL 2026-11-03, 10:00–10:05, 1s snapshots
  bundled sample : checked 301 book snapshots, 0 top-of-book mismatches
  full parsed day: checked 301 book snapshots, 0 top-of-book mismatches  (~4s)
```

## Run it

```bash
cd server/dataloaders
python3 query_back.py 20261103 AAPL      # auto-uses OneTick-lite when OneTick is absent
python3 onetick_lite.py                   # inspect the store directly (30s snapshots)
python3 tests/test_onetick_lite.py        # 7/7 — incl. store-book == order_book equivalence
```

## How OneTick drops back in

`query_back.py` tries `import onetick.query` first and only falls back to OneTick-lite
when it's missing. **When the instructor's VM lands, nothing changes** — the real
OneTick path runs automatically, and OneTick-lite stays as a local cross-check. The
two query functions have matching signatures/outputs, so the swap is zero-rewrite.

## Scope / honesty

- SQLite was chosen because it's **zero-install** and nothing for the team to set up.
  A columnar store (DuckDB) would be a drop-in with a stronger "real tick DB" story;
  the SQL logic is standard. Swapping the backend touches only `onetick_lite.py`.
- This is an **interim stand-in**, not a replacement for the graded OneTick load. It
  keeps Will (example queries, validation script — issues #23/#24) and the backtest
  validation moving while OneTick access is blocked, and makes the final report's
  story stronger: validated locally *and* ready for OneTick.
