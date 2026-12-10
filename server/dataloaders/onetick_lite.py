"""OneTick-lite: a local, dependency-free tick store that stands in for OneTick.

While access to the real OneTick server + license is blocked, this fills the same
station: it ingests the exact same trades/price-level loader CSVs that
``load_iex.sh`` feeds OneTick, holds them in a local SQLite database, and answers
the same two queries ``query_back.py`` needs:

    query_trades(con, symbol, start, end)
    query_book_snapshots(con, symbol, start, end, bucket_interval, levels)

with the same row shape (TIMESTAMP, BID_PRICE1, BID_SIZE1, ASK_PRICE1, ASK_SIZE1).
So ``query_back.py`` reconciles against it unchanged, and the real OneTick drops
back in with no code change the moment the VM lands.

Why this proves something: the order book here is reconstructed by **SQL inside the
store** (an as-of "latest event per price level up to time T" query), completely
independently of ``backtester/order_book.py``. When the two agree at every
snapshot, that is the same lossless-equivalence proof the OneTick path gives --
the data survived the load into the store and the store's query rebuilds the same
book -- just against a local SQLite engine instead of OneTick's ObSnapshotFlat.

Backend note: SQLite is used only because it ships with Python (zero install, no
license, nothing for the team to set up). A columnar store (DuckDB) would be a
drop-in with a stronger "real tick DB" story; the query logic is standard SQL.

Nothing here imports OneTick, pandas, or any third-party package.
"""
from __future__ import annotations

import csv
import gzip
import os
import sqlite3
from datetime import datetime, timezone


def _open_csv(path: str):
    """Open a .csv or .csv.gz transparently, text mode."""
    if path.endswith(".gz"):
        return gzip.open(path, "rt", newline="")
    return open(path, newline="")

# IEX PRL semantics (mirrors backtester/order_book.py):
#   ASK column : 0 = bid, 1 = ask
#   Record Type: 'R' = set this level to Size, 'Z' = remove it
#   a level is "live" when its latest event is an 'R' with Size > 0.


def connect(path: str = ":memory:") -> sqlite3.Connection:
    """Open the store and create the (trd, prl) schema if absent."""
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS prl (
            pct    INTEGER,   -- Packet Capture Time (ns) -- the load-primary clock
            send   INTEGER,   -- Send Time (ns)
            mid    INTEGER,   -- Message ID (sequence; pct tiebreak)
            symbol TEXT,
            side   INTEGER,   -- 0 = bid, 1 = ask  (the ASK column)
            price  REAL,
            size   INTEGER,
            is_set INTEGER    -- 1 = set level to size, 0 = remove
        );
        CREATE TABLE IF NOT EXISTS trd (
            pct    INTEGER,
            send   INTEGER,
            mid    INTEGER,
            symbol TEXT,
            price  REAL,
            size   INTEGER
        );
        """
    )
    return con


_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _to_ns(t) -> int:
    """Accept epoch-ns int or a datetime -> epoch nanoseconds, microsecond-exact.

    Uses an integer timedelta (not int(t.timestamp()) * 1e9, which floored to whole
    seconds) so a window bound with sub-second precision isn't shifted by up to ~1s.
    """
    if isinstance(t, datetime):
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        d = t - _EPOCH
        return (d.days * 86_400 + d.seconds) * 1_000_000_000 + d.microseconds * 1_000
    return int(t)


def ingest(con: sqlite3.Connection, trd_csv: str, prl_csv: str) -> tuple[int, int]:
    """Load one day's trades + price levels into the store. Returns (n_trd, n_prl).

    Idempotent per connection only in the sense that a fresh in-memory store starts
    empty; against a file store, drop/recreate before re-ingesting a date.
    """
    prl_rows = []
    with _open_csv(prl_csv) as f:
        for r in csv.DictReader(f):
            size = int(r["Size"])
            is_set = 1 if (r["Record Type"] == "R" and size > 0) else 0
            prl_rows.append((
                int(r["Packet Capture Time"]), int(r["Send Time"]), int(r["Message ID"]),
                r["Symbol"], int(r["ASK"]), float(r["Price"]), size, is_set,
            ))
    trd_rows = []
    with _open_csv(trd_csv) as f:
        for r in csv.DictReader(f):
            trd_rows.append((
                int(r["Packet Capture Time"]), int(r["Send Time"]), int(r["Message ID"]),
                r["Symbol"], float(r["Price"]), int(r["Size"]),
            ))
    con.executemany(
        "INSERT INTO prl(pct,send,mid,symbol,side,price,size,is_set) VALUES (?,?,?,?,?,?,?,?)",
        prl_rows)
    con.executemany(
        "INSERT INTO trd(pct,send,mid,symbol,price,size) VALUES (?,?,?,?,?,?)", trd_rows)
    con.commit()
    con.executescript(
        "CREATE INDEX IF NOT EXISTS prl_sym_pct ON prl(symbol, pct);"
        "CREATE INDEX IF NOT EXISTS trd_sym_pct ON trd(symbol, pct);")
    return len(trd_rows), len(prl_rows)


# ---- queries that mirror the OneTick interface query_back.py calls --------------

def query_trades(con: sqlite3.Connection, symbol: str, start, end) -> list[dict]:
    """Trades (T) in [start, end], oldest first -- Will's example query #1
    (OneTick: TRD tick type for IEX::<symbol>)."""
    rows = con.execute(
        "SELECT pct, price, size FROM trd "
        "WHERE symbol = ? AND pct BETWEEN ? AND ? ORDER BY pct, mid",
        (symbol, _to_ns(start), _to_ns(end))).fetchall()
    return [{"TIMESTAMP": p, "PRICE": pr, "SIZE": s} for p, pr, s in rows]


def query_prl(con: sqlite3.Connection, symbol: str, start, end) -> list[dict]:
    """Raw price-level (PRL) updates in [start, end], oldest first -- Will's example
    query #2 (OneTick: PRL tick type). Each row is one book update, not a snapshot."""
    rows = con.execute(
        "SELECT pct, side, price, size FROM prl "
        "WHERE symbol = ? AND pct BETWEEN ? AND ? ORDER BY pct, mid",
        (symbol, _to_ns(start), _to_ns(end))).fetchall()
    return [{"TIMESTAMP": p, "SIDE": ("ASK" if s == 1 else "BID"), "PRICE": pr, "SIZE": sz}
            for p, s, pr, sz in rows]


def query_vwap(con: sqlite3.Connection, symbol: str, start, end) -> dict:
    """Volume-weighted average trade price over [start, end] -- Will's aggregate
    example query #3 (the VWAP-style aggregate). Returns vwap, total volume, count."""
    pv, vol, n = con.execute(
        "SELECT sum(price * size), sum(size), count(*) FROM trd "
        "WHERE symbol = ? AND pct BETWEEN ? AND ?",
        (symbol, _to_ns(start), _to_ns(end))).fetchone()
    return {"vwap": (pv / vol) if vol else None, "volume": vol or 0, "trades": n}


# As-of top-of-book at a single boundary, computed entirely in SQL: for each
# (side, price) take the latest event by (pct, mid); a level is live if that event
# is a 'set'. best bid = highest live bid price; best ask = lowest live ask price.
_BOOK_AT = """
WITH latest AS (
    SELECT side, price, size,
           ROW_NUMBER() OVER (PARTITION BY side, price ORDER BY pct DESC, mid DESC) AS rn,
           is_set
    FROM prl
    WHERE symbol = ? AND pct <= ?
),
live AS (SELECT side, price, size FROM latest WHERE rn = 1 AND is_set = 1)
SELECT
    (SELECT max(price) FROM live WHERE side = 0) AS bid_price,
    (SELECT size  FROM live WHERE side = 0 AND price = (SELECT max(price) FROM live WHERE side = 0)) AS bid_size,
    (SELECT min(price) FROM live WHERE side = 1) AS ask_price,
    (SELECT size  FROM live WHERE side = 1 AND price = (SELECT min(price) FROM live WHERE side = 1)) AS ask_size
"""


def book_at(con: sqlite3.Connection, symbol: str, t) -> dict:
    """Top-of-book snapshot at a single instant `t` (epoch ns or datetime), built
    entirely by SQL. One row: TIMESTAMP + BID_PRICE1/BID_SIZE1/ASK_PRICE1/ASK_SIZE1.
    """
    t_ns = _to_ns(t)
    bid_p, bid_s, ask_p, ask_s = con.execute(_BOOK_AT, (symbol, t_ns)).fetchone()
    return {"TIMESTAMP": t_ns, "BID_PRICE1": bid_p, "BID_SIZE1": bid_s,
            "ASK_PRICE1": ask_p, "ASK_SIZE1": ask_s}


# Depth-N as-of book: the same live-level logic as _BOOK_AT, but returns the top-N
# live levels per side instead of only level 1. Feeds the 3D viz export, which needs
# the full ladder per time slice (see docs/superpowers/plans/2026-12-10-viz-data-contract.md).
_LIVE_CTE = """
WITH latest AS (
    SELECT side, price, size,
           ROW_NUMBER() OVER (PARTITION BY side, price ORDER BY pct DESC, mid DESC) AS rn,
           is_set
    FROM prl
    WHERE symbol = ? AND pct <= ?
),
live AS (SELECT side, price, size FROM latest WHERE rn = 1 AND is_set = 1)
"""


def book_depth_at(con: sqlite3.Connection, symbol: str, t, levels: int = 10) -> dict:
    """Top-``levels`` live book snapshot at a single instant ``t`` (epoch ns or
    datetime), built entirely by SQL.

    Returns ``{"TIMESTAMP": ns, "bids": [{"price", "size"}, ...],
    "asks": [...]}`` -- bids best-first (price desc), asks best-first (price asc),
    each at most ``levels`` long, only live levels (size > 0). A side with no live
    levels is an empty list, never ``None``.
    """
    t_ns = _to_ns(t)
    bids = con.execute(
        _LIVE_CTE + "SELECT price, size FROM live WHERE side = 0 ORDER BY price DESC LIMIT ?",
        (symbol, t_ns, levels)).fetchall()
    asks = con.execute(
        _LIVE_CTE + "SELECT price, size FROM live WHERE side = 1 ORDER BY price ASC LIMIT ?",
        (symbol, t_ns, levels)).fetchall()
    return {"TIMESTAMP": t_ns,
            "bids": [{"price": p, "size": s} for p, s in bids],
            "asks": [{"price": p, "size": s} for p, s in asks]}


def query_book_depth(con: sqlite3.Connection, symbol: str, start, end,
                     bucket_interval: int = 1, levels: int = 10) -> list[dict]:
    """Depth-``levels`` book snapshot at each bucket boundary across [start, end].

    Mirrors ``query_book_snapshots`` but returns the full ladder per bucket (what the
    viz export consumes). ``bucket_interval`` is in seconds. Same O(buckets x rows)
    cost note applies: each bucket is an independent as-of query.
    """
    start_ns, end_ns = _to_ns(start), _to_ns(end)
    step = bucket_interval * 1_000_000_000
    out, b = [], start_ns
    while b <= end_ns:
        out.append(book_depth_at(con, symbol, b, levels))
        b += step
    return out


def query_book_snapshots(con: sqlite3.Connection, symbol: str, start, end,
                         bucket_interval: int = 1, levels: int = 5) -> list[dict]:
    """Top-of-book snapshot at each bucket boundary across [start, end].

    Mirrors OneTick's ObSnapshotFlat output: one row per bucket. `bucket_interval`
    is in seconds; `levels` is accepted for interface parity -- top-of-book (level
    1) is what query_back.py reconciles.

    Cost: each bucket is rebuilt by an independent as-of query (book_at), i.e.
    O(buckets x rows) -- fine for the bounded validation window (a few hundred
    buckets, runs on the full day in ~4s), but a single windowed SQL query would be
    the set-based optimization if this were ever run bucket-by-bucket over a day.
    """
    start_ns, end_ns = _to_ns(start), _to_ns(end)
    step = bucket_interval * 1_000_000_000
    out, b = [], start_ns
    while b <= end_ns:
        out.append(book_at(con, symbol, b))
        b += step
    return out


def load_day(trd_csv: str, prl_csv: str, path: str = ":memory:") -> sqlite3.Connection:
    """Convenience: fresh store + ingest one day. Returns the open connection."""
    con = connect(path)
    ingest(con, trd_csv, prl_csv)
    return con


if __name__ == "__main__":
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    sample = os.path.join(here, "example_data", "iex_20261103")
    trd = sys.argv[1] if len(sys.argv) > 1 else os.path.join(sample, "aapl_1000_1005_trd.csv")
    prl = sys.argv[2] if len(sys.argv) > 2 else os.path.join(sample, "aapl_1000_1005_prl.csv")
    con = load_day(trd, prl)
    n_trd = con.execute("SELECT count(*) FROM trd").fetchone()[0]
    n_prl = con.execute("SELECT count(*) FROM prl").fetchone()[0]
    lo, hi = con.execute("SELECT min(pct), max(pct) FROM prl").fetchone()
    snaps = query_book_snapshots(con, "AAPL", lo, hi, bucket_interval=30)
    print(f"OneTick-lite store: {n_trd} trades, {n_prl} price-level events loaded")
    print(f"book snapshots every 30s ({len(snaps)} buckets):")
    for s in snaps:
        print(f"  {s['TIMESTAMP']}: bid {s['BID_PRICE1']} x {s['BID_SIZE1']}   "
              f"ask {s['ASK_PRICE1']} x {s['ASK_SIZE1']}")
