"""Query parsed IEX back out of OneTick and validate it against our own book.

This is the 'query-back' half of W3 (loading is load_iex.sh). It pulls the data
back out of OneTick and proves OneTick's reconstructed order book matches the
book we build directly from the source CSV with backtester/order_book.py — the
same lossless-equivalence idea as the SS feed-replay, but through OneTick.

The OneTick queries need a running OneTick + license (onetick.query). The source
reconstruction and the comparison logic need neither, so without OneTick this
still runs the source side (proving it works) and is ready to run the full
validation the moment access lands. OTQ patterns follow
server/parsers/notebooks/explore_data.ipynb (ObSnapshotFlat for the book);
start/end window and the ObSnapshotFlat column names may need a small tune
against the live instance.

Usage:  python3 query_back.py [DATADATE] [SYMBOL]
"""
from __future__ import annotations
import os
import sys
import csv
import gzip
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "backtester"))
from order_book import OrderBook  # noqa: E402

DB = os.environ.get("DB", "IEX")
SAMPLE = os.path.join(HERE, "example_data", "iex_20261103")


# ---- source side (runs now, no OneTick) ------------------------------------
def _load_prl_rows(prl_csv: str, time_field: str, sort_by_time: bool = False):
    """Parse the PRL CSV once -> rows (message_id, t_ns, is_ask, price, size, rt).

    `time_field` picks which timestamp column becomes t_ns (the clock a cutoff is
    compared against). Sorted by Message ID (sequence order) by default, or by
    (t_ns, message_id) when `sort_by_time` -- the latter lets a caller sweep the
    rows once in timestamp order.
    """
    rows = []
    opener = gzip.open if prl_csv.endswith(".gz") else open
    with opener(prl_csv, "rt", newline="") as f:
        for r in csv.DictReader(f):
            rows.append((int(r["Message ID"]), int(r[time_field]), int(r["ASK"]),
                         float(r["Price"]), int(r["Size"]), r["Record Type"]))
    rows.sort(key=(lambda x: (x[1], x[0])) if sort_by_time else (lambda x: x[0]))
    return rows


def source_book_at(prl_csv: str, cutoff_ns: int, time_field: str = "Send Time") -> OrderBook:
    """Our ground-truth book: apply every PRL row whose timestamp is <= cutoff_ns,
    in Message ID (sequence) order.

    Rows are ordered by Message ID, which is NOT the same as timestamp order, so a
    later-id row can carry an earlier timestamp. We `continue` (filter), never
    `break`, so a single out-of-order timestamp can't truncate the book early.
    """
    book = OrderBook()
    for _mid, t, ask, price, size, rt in _load_prl_rows(prl_csv, time_field):
        if t <= cutoff_ns:
            book.apply(ask, price, size, rt)
    return book


# ---- OneTick side (needs a running OneTick + license) ----------------------
def query_trades(symbol: str, start, end):
    import onetick.query as otq
    g = otq.Graph(otq.Passthrough().tick_type("TRD"))
    return otq.run(g, symbols=f"{DB}::{symbol}", start=start, end=end)


def query_book_snapshots(symbol: str, start, end, bucket_interval=1, levels=5):
    """Order-book snapshots reconstructed inside OneTick from PRL ticks."""
    import onetick.query as otq
    g = otq.Graph(otq.Chainlet(
        otq.ObSnapshotFlat(bucket_interval=bucket_interval,
                           bucket_interval_units="SECONDS",
                           max_levels=levels).tick_type("PRL"),
        otq.Table(fields="TIMESTAMP, BID_PRICE1, BID_SIZE1, ASK_PRICE1, ASK_SIZE1",
                  keep_input_fields=True)))
    return otq.run(g, symbols=f"{DB}::{symbol}", start=start, end=end)


# ---- validation: OneTick book vs our book ----------------------------------
def _nz(x):
    try:
        v = float(x)
        return None if v != v else v          # NaN -> None (empty side)
    except (TypeError, ValueError):
        return None


def _reconcile(prl_csv: str, snapshot_rows):
    """Reconcile a stream of book snapshots against our own source-of-truth book.

    `snapshot_rows` is any iterable of mapping rows carrying TIMESTAMP +
    BID_PRICE1/ASK_PRICE1 -- OneTick's ObSnapshotFlat DataFrame rows OR
    OneTick-lite's dict rows go through the IDENTICAL logic here, so the store
    backend never changes what "validated" means.

    Two things the obvious loop gets wrong, fixed here:
    * Clock: the store buckets snapshots on its load-primary timestamp, which is
      COLLECTION_TIME = Packet Capture Time (format.cfg `time_index=0`). We cut our
      book on that same column, not Send Time, so the two books cover the same
      events at each snapshot instead of drifting by the capture->send latency.
    * Cost: we sweep the PRL rows ONCE in timestamp order, advancing a running book
      to each snapshot boundary (O(rows + snapshots)), rather than re-reading and
      re-sorting the whole file per snapshot (O(snapshots x rows)).
    """
    rows = _load_prl_rows(prl_csv, "Packet Capture Time", sort_by_time=True)
    book, i, n = OrderBook(), 0, len(rows)
    mismatches, checked = [], 0
    for row in snapshot_rows:
        ts = row["TIMESTAMP"]
        ts_ns = int(ts.value) if hasattr(ts, "value") else int(ts)
        while i < n and rows[i][1] <= ts_ns:          # advance book to this snapshot
            _mid, _t, ask, price, size, rt = rows[i]
            book.apply(ask, price, size, rt)
            i += 1
        checked += 1
        my_bid, my_ask = book.best_bid(), book.best_ask()
        my_bid_sz = book.bids.get(my_bid) if my_bid is not None else None
        my_ask_sz = book.asks.get(my_ask) if my_ask is not None else None
        ot_bid, ot_ask = _nz(row.get("BID_PRICE1")), _nz(row.get("ASK_PRICE1"))
        ot_bid_sz, ot_ask_sz = _nz(row.get("BID_SIZE1")), _nz(row.get("ASK_SIZE1"))
        # compare price AND size at top-of-book, so corrupted sizes (or swapped
        # size/price) can't round-trip as "0 mismatches" behind matching prices.
        if (my_bid != ot_bid or my_ask != ot_ask
                or my_bid_sz != ot_bid_sz or my_ask_sz != ot_ask_sz):
            mismatches.append((ts_ns, my_bid, my_bid_sz, my_ask, my_ask_sz,
                               ot_bid, ot_bid_sz, ot_ask, ot_ask_sz))
    return checked, mismatches


def validate(symbol: str, prl_csv: str, start, end, bucket_interval=1):
    """OneTick path: reconcile OneTick's ObSnapshotFlat top-of-book against ours."""
    snaps = query_book_snapshots(symbol, start, end, bucket_interval)
    df = snaps[symbol] if isinstance(snaps, dict) else snaps
    return _reconcile(prl_csv, (row for _, row in df.iterrows()))


def validate_lite(symbol: str, prl_csv: str, trd_csv: str, start, end, bucket_interval=1):
    """OneTick-lite path: load the same CSVs into the local SQLite store, query the
    book back out of the store, and reconcile against ours. Same proof as the
    OneTick path, no OneTick required -- used automatically when OneTick is absent.
    """
    import onetick_lite
    con = onetick_lite.load_day(trd_csv, prl_csv)
    snaps = onetick_lite.query_book_snapshots(con, symbol, start, end, bucket_interval)
    # _reconcile re-reads prl_csv directly (not from the store) ON PURPOSE: the
    # ground-truth book is rebuilt from the raw CSV independently of the store's book,
    # so a match is a genuine cross-check. That second read is the point, not
    # redundant work -- serving it from the store would make the proof circular.
    return _reconcile(prl_csv, snaps)


def _resolve_pair(datadate):
    """Resolve the (trd, prl) pair together: the first extension (.csv preferred over
    .csv.gz) for which BOTH files exist, so the pair is always the same format and
    the same session; else fall back to the bundled sample pair."""
    for ext in (".csv", ".csv.gz"):
        trd = os.path.join(SAMPLE, f"{datadate}_trd{ext}")
        prl = os.path.join(SAMPLE, f"{datadate}_prl{ext}")
        if os.path.exists(trd) and os.path.exists(prl):
            return trd, prl
    return (os.path.join(SAMPLE, "aapl_1000_1005_trd.csv"),
            os.path.join(SAMPLE, "aapl_1000_1005_prl.csv"))


if __name__ == "__main__":
    datadate = sys.argv[1] if len(sys.argv) > 1 else "20261103"
    symbol = sys.argv[2] if len(sys.argv) > 2 else "AAPL"
    trd, prl = _resolve_pair(datadate)
    d = datetime.strptime(datadate, "%Y%m%d")
    et = timezone(timedelta(hours=-5))
    start = datetime(d.year, d.month, d.day, 10, 0, tzinfo=et)
    end = datetime(d.year, d.month, d.day, 10, 5, tzinfo=et)

    # Prefer the real OneTick; fall back to the local OneTick-lite store when the
    # OneTick client/license isn't present (the current, instructor-blocked state).
    try:
        import onetick.query  # noqa: F401
        backend = "OneTick"
        checked, mm = validate(symbol, prl, start, end)
    except ImportError:
        backend = "OneTick-lite (local SQLite store)"
        checked, mm = validate_lite(symbol, prl, trd, start, end)

    print(f"[{backend}] checked {checked} book snapshots, {len(mm)} top-of-book mismatches")
    for ts, ob, obs, oa, oas, tb, tbs, ta, tas in mm[:10]:
        print(f"  {ts}: ours {ob}x{obs}/{oa}x{oas}  store {tb}x{tbs}/{ta}x{tas}")
    sys.exit(0 if not mm else 1)
