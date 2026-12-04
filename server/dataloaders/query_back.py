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
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "backtester"))
from order_book import OrderBook  # noqa: E402

DB = os.environ.get("DB", "IEX")
SAMPLE = os.path.join(HERE, "example_data", "iex_20261103")


# ---- source side (runs now, no OneTick) ------------------------------------
def source_book_at(prl_csv: str, cutoff_ns: int) -> OrderBook:
    """Our ground-truth book: apply PRL rows (in Message ID order) up to cutoff_ns."""
    rows = []
    with open(prl_csv, newline="") as f:
        for r in csv.DictReader(f):
            rows.append((int(r["Message ID"]), int(r["Send Time"]), int(r["ASK"]),
                         float(r["Price"]), int(r["Size"]), r["Record Type"]))
    rows.sort(key=lambda x: x[0])
    book = OrderBook()
    for _mid, send, ask, price, size, rt in rows:
        if send > cutoff_ns:
            break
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


def validate(symbol: str, prl_csv: str, start, end, bucket_interval=1):
    """Compare OneTick's ObSnapshotFlat top-of-book to ours at each snapshot."""
    snaps = query_book_snapshots(symbol, start, end, bucket_interval)
    df = snaps[symbol] if isinstance(snaps, dict) else snaps
    mismatches, checked = [], 0
    for _, row in df.iterrows():
        ts = row["TIMESTAMP"]
        ts_ns = int(ts.value) if hasattr(ts, "value") else int(ts)
        ours = source_book_at(prl_csv, ts_ns)
        checked += 1
        ot_bid, ot_ask = _nz(row.get("BID_PRICE1")), _nz(row.get("ASK_PRICE1"))
        if ours.best_bid() != ot_bid or ours.best_ask() != ot_ask:
            mismatches.append((ts_ns, ours.best_bid(), ours.best_ask(), ot_bid, ot_ask))
    return checked, mismatches


def _resolve_prl(datadate):
    p = os.path.join(SAMPLE, f"{datadate}_prl.csv")
    return p if os.path.exists(p) else os.path.join(SAMPLE, "aapl_1000_1005_prl.csv")


if __name__ == "__main__":
    datadate = sys.argv[1] if len(sys.argv) > 1 else "20261103"
    symbol = sys.argv[2] if len(sys.argv) > 2 else "AAPL"
    prl = _resolve_prl(datadate)
    d = datetime.strptime(datadate, "%Y%m%d")
    et = timezone(timedelta(hours=-5))
    start = datetime(d.year, d.month, d.day, 10, 0, tzinfo=et)
    end = datetime(d.year, d.month, d.day, 10, 5, tzinfo=et)

    try:
        import onetick.query  # noqa: F401
    except ImportError:
        print("onetick.query not installed — the OneTick query-back runs once the "
              "license is in. Exercising the source side so the prep isn't vacuous:")
        b = source_book_at(prl, 2 ** 63)
        print(f"  source book over {os.path.basename(prl)}: "
              f"best bid {b.best_bid()}  best ask {b.best_ask()}  "
              f"({len(b.bids)} bid / {len(b.asks)} ask levels)")
        print("  -> after load_iex.sh on a live OneTick, this will reconcile OneTick's "
              "ObSnapshotFlat book against the above, snapshot by snapshot.")
        sys.exit(0)

    checked, mm = validate(symbol, prl, start, end)
    print(f"checked {checked} OneTick snapshots, {len(mm)} top-of-book mismatches")
    for ts, ob, oa, tb, ta in mm[:10]:
        print(f"  {ts}: ours {ob}/{oa}  onetick {tb}/{ta}")
    sys.exit(0 if not mm else 1)
