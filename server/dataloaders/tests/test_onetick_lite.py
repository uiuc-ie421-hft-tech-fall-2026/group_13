"""Tests for OneTick-lite -- the local SQLite stand-in for OneTick.

The central test is the same equivalence the OneTick path is graded on: the book
the store reconstructs with SQL must match, at every snapshot, the book built
independently by backtester/order_book.py. If they agree, the data survived the
load into the store and the store's query rebuilds it losslessly.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))                       # dataloaders/
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "backtester"))

import onetick_lite as otl
import query_back as qb
from order_book import OrderBook

SAMPLE = os.path.join(HERE, "..", "example_data", "iex_20261103")
TRD = os.path.join(SAMPLE, "aapl_1000_1005_trd.csv")
PRL = os.path.join(SAMPLE, "aapl_1000_1005_prl.csv")


# ---- ingest -----------------------------------------------------------------
def test_ingest_loads_both_tables():
    con = otl.load_day(TRD, PRL)
    n_trd = con.execute("SELECT count(*) FROM trd").fetchone()[0]
    n_prl = con.execute("SELECT count(*) FROM prl").fetchone()[0]
    assert n_trd == 576 and n_prl == 865


def test_is_set_flag_distinguishes_set_from_remove():
    con = otl.load_day(TRD, PRL)
    # every stored event is either a set (R, size>0) or a remove, never both
    bad = con.execute("SELECT count(*) FROM prl WHERE is_set NOT IN (0,1)").fetchone()[0]
    assert bad == 0


# ---- book reconstruction correctness (hand-built) ---------------------------
def _mem_store(events):
    """events: (pct, mid, side, price, size, record_type) -> in-memory store."""
    con = otl.connect()
    rows = [(pct, pct, mid, "AAPL", side, float(price), int(size),
             1 if (rt == "R" and size > 0) else 0)
            for pct, mid, side, price, size, rt in events]
    con.executemany(
        "INSERT INTO prl(pct,send,mid,symbol,side,price,size,is_set) VALUES (?,?,?,?,?,?,?,?)",
        rows)
    con.commit()
    return con


def test_book_at_set_resize_remove():
    con = _mem_store([
        (10, 1, 0, 100.0, 5, "R"),    # bid 100 x5
        (11, 2, 1, 100.2, 7, "R"),    # ask 100.2 x7
        (12, 3, 0, 100.0, 9, "R"),    # resize bid 100 -> 9
        (13, 4, 0, 99.9, 4, "R"),     # bid 99.9 x4 (not best)
        (14, 5, 1, 100.2, 0, "Z"),    # remove ask 100.2
    ])
    at14 = otl.book_at(con, "AAPL", 14)                   # state after every event
    assert at14["BID_PRICE1"] == 100.0 and at14["BID_SIZE1"] == 9   # resized, still best
    assert at14["ASK_PRICE1"] is None                     # the only ask was removed
    at11 = otl.book_at(con, "AAPL", 11)                   # before the resize/remove
    assert at11["ASK_PRICE1"] == 100.2 and at11["ASK_SIZE1"] == 7
    assert at11["BID_PRICE1"] == 100.0 and at11["BID_SIZE1"] == 5


def test_latest_event_wins_at_same_time():
    # two events on the same level at the same pct: the higher Message ID is latest
    con = _mem_store([
        (10, 1, 0, 100.0, 5, "R"),
        (10, 2, 0, 100.0, 8, "R"),    # same pct, higher mid -> this one wins
    ])
    assert otl.book_at(con, "AAPL", 10)["BID_SIZE1"] == 8


# ---- the equivalence that matters: store book == order_book.py book ----------
def test_store_book_matches_order_book_every_snapshot():
    """The whole point: SQL-reconstructed book == our reference book, all 301
    one-second snapshots across the sample window. Reuses query_back._reconcile,
    the exact logic the OneTick path is validated with."""
    lo, hi = _window()
    con = otl.load_day(TRD, PRL)
    snaps = otl.query_book_snapshots(con, "AAPL", lo, hi, bucket_interval=1)
    checked, mismatches = qb._reconcile(PRL, snaps)
    assert checked == 301
    assert mismatches == []


def test_validate_lite_end_to_end_zero_mismatches():
    lo, hi = _window()
    checked, mm = qb.validate_lite("AAPL", PRL, TRD, lo, hi)
    assert checked == 301 and mm == []


def test_reconcile_catches_size_corruption():
    """The proof must check sizes, not just prices: a snapshot with the right
    top-of-book price but a wrong size has to be flagged as a mismatch."""
    lo, hi = _window()
    con = otl.load_day(TRD, PRL)
    snaps = otl.query_book_snapshots(con, "AAPL", lo, hi, bucket_interval=1)
    assert qb._reconcile(PRL, snaps)[1] == []       # clean to start
    for s in snaps:                                 # corrupt one bid size, keep price
        if s["BID_SIZE1"] is not None:
            s["BID_SIZE1"] += 7
            break
    assert len(qb._reconcile(PRL, snaps)[1]) >= 1


# ---- depth-N book (viz data contract, Task 1) -------------------------------
def _depth_fixture():
    """bids 100.00x5, 99.99x3, 99.98x6(removed); asks 100.02x4, 100.03x7."""
    return _mem_store([
        (10, 1, 0, 100.00, 5, "R"),
        (11, 2, 0, 99.99, 3, "R"),
        (12, 3, 0, 99.98, 6, "R"),     # removed below
        (13, 4, 1, 100.02, 4, "R"),
        (14, 5, 1, 100.03, 7, "R"),
        (15, 6, 0, 99.98, 0, "Z"),     # remove the 99.98 bid
    ])


def test_book_depth_returns_sorted_live_levels():
    con = _depth_fixture()
    b = otl.book_depth_at(con, "AAPL", 15, levels=5)
    assert [l["price"] for l in b["bids"]] == [100.00, 99.99]      # 99.98 removed, desc
    assert b["bids"][0] == {"price": 100.00, "size": 5}
    assert [l["price"] for l in b["asks"]] == [100.02, 100.03]     # asc, best first
    assert all(l["size"] > 0 for l in b["bids"] + b["asks"])
    assert b["TIMESTAMP"] == 15


def test_book_depth_respects_levels_cap():
    con = _depth_fixture()
    b = otl.book_depth_at(con, "AAPL", 15, levels=1)
    assert len(b["bids"]) == 1 and len(b["asks"]) == 1
    assert b["bids"][0]["price"] == 100.00 and b["asks"][0]["price"] == 100.02


def test_query_book_depth_one_per_bucket():
    con = _depth_fixture()
    rows = otl.query_book_depth(con, "AAPL", 10, 10 + 2_000_000_000, bucket_interval=1, levels=5)
    assert len(rows) == 3                           # boundaries at 10, +1s, +2s
    assert all("bids" in r and "asks" in r for r in rows)


# ---- trades query -----------------------------------------------------------
def test_query_trades_window_and_order():
    con = otl.load_day(TRD, PRL)
    lo, hi = _window()
    trades = otl.query_trades(con, "AAPL", lo, hi)
    assert len(trades) > 0
    ts = [t["TIMESTAMP"] for t in trades]
    assert ts == sorted(ts)                       # oldest first
    lo_ns, hi_ns = otl._to_ns(lo), otl._to_ns(hi)
    assert all(lo_ns <= t <= hi_ns for t in ts)   # all within the window


def _window():
    from datetime import datetime, timezone, timedelta
    et = timezone(timedelta(hours=-5))
    return (datetime(2026, 11, 3, 10, 0, tzinfo=et),
            datetime(2026, 11, 3, 10, 5, tzinfo=et))


# ---- Will's example queries: PRL + VWAP -------------------------------------
def test_query_prl_window_and_shape():
    con = otl.load_day(TRD, PRL)
    lo, hi = _window()
    prl = otl.query_prl(con, "AAPL", lo, hi)
    assert len(prl) > 0
    assert set(prl[0]) == {"TIMESTAMP", "SIDE", "PRICE", "SIZE"}
    assert all(r["SIDE"] in ("BID", "ASK") for r in prl)
    ts = [r["TIMESTAMP"] for r in prl]
    assert ts == sorted(ts)                         # oldest first


def test_query_vwap_matches_manual():
    con = otl.load_day(TRD, PRL)
    lo, hi = _window()
    v = otl.query_vwap(con, "AAPL", lo, hi)
    trades = otl.query_trades(con, "AAPL", lo, hi)
    pv = sum(t["PRICE"] * t["SIZE"] for t in trades)
    vol = sum(t["SIZE"] for t in trades)
    assert v["trades"] == len(trades) and v["volume"] == vol
    assert abs(v["vwap"] - pv / vol) < 1e-9


# ---- gz support + Will's reference counts (guards the committed full-day data) --
_GZ_TRD = os.path.join(SAMPLE, "20261103_trd.csv.gz")
_GZ_PRL = os.path.join(SAMPLE, "20261103_prl.csv.gz")


def test_gz_full_day_loads_with_expected_counts():
    # the gz reference data is committed, so its absence is a real failure (a silent
    # skip would let a broken/missing reference dataset pass unnoticed).
    assert os.path.exists(_GZ_TRD) and os.path.exists(_GZ_PRL), \
        "committed full-day reference data is missing from example_data/iex_20261103/"
    con = otl.load_day(_GZ_TRD, _GZ_PRL)
    # these are the counts Will's issue #23 checks against -- pin them
    assert con.execute("SELECT count(*) FROM trd").fetchone()[0] == 37651
    assert con.execute("SELECT count(*) FROM prl").fetchone()[0] == 75546


if __name__ == "__main__":
    import traceback
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = 0
    for fn in fns:
        try:
            fn(); passed += 1; print(f"PASS {fn.__name__}")
        except Exception:
            print(f"FAIL {fn.__name__}"); traceback.print_exc()
    print(f"\n{passed}/{len(fns)} passed")
    sys.exit(0 if passed == len(fns) else 1)
