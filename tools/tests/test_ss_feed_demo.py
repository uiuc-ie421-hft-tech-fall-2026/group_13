"""Tests for the feed-replay reconciliation harness (tools/ss_feed_demo.py).

The key regression: a trade arriving while the book-tick count already sits on a
checkpoint multiple must NOT trigger a duplicate snapshot. A duplicate shifts
every later checkpoint by one, which previously turned a perfectly lossless feed
into 145/151 phantom "mismatches".
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))                 # tools/
sys.path.insert(0, os.path.join(HERE, "..", "..", "backtester"))  # backtester/

from csv_to_text_tick import ns_to_str
from order_book import OrderBook
import ss_feed_demo as D


def bline(seq, ask, price, size):
    side = 2 if ask == 1 else 1
    return "%s,%s,%d,P,IEX,%d,%.6f,%d,,,,1" % (ns_to_str(seq), ns_to_str(seq), seq, side, price, size)


def tline(seq, price, size):
    return "%s,%s,%d,T,IEX,%.6f,%d" % (ns_to_str(seq), ns_to_str(seq), seq, price, size)


def test_trade_on_checkpoint_boundary_does_not_duplicate():
    # EVERY=2. Book ticks at seq 1,2 (cp#1), then a TRADE at seq 3 sitting on the
    # boundary (n_book==2), then book ticks 4,5 (cp#2). Must be exactly 2 snaps.
    lines = [
        bline(1, 0, 100.00, 10),
        bline(2, 1, 100.10, 8),     # n_book=2 -> checkpoint 1
        tline(3, 100.05, 5),        # trade while n_book==2 -> must NOT snapshot
        bline(4, 0, 100.01, 7),
        bline(5, 1, 100.09, 6),     # n_book=4 -> checkpoint 2
    ]
    # source snapshots at the same ordinals, built directly (no text-tick)
    book = OrderBook(); src = []
    bks = [(0, 100.00, 10), (1, 100.10, 8), (0, 100.01, 7), (1, 100.09, 6)]
    for i, (ask, price, size) in enumerate(bks, 1):
        book.apply(ask, price, size, "R")
        if i % 2 == 0:
            src.append(D.book_snapshot(book))

    reader, rep, chart, mono, consumed = D.reconcile_stream(iter(lines), src, every=2)
    assert len(rep) == 2, f"expected 2 checkpoints, got {len(rep)} (duplicate snapshot bug)"
    assert consumed == 5 and reader.n_trades == 1 and reader.n_book == 4
    mismatches = [i for i, (s, r) in enumerate(zip(src, rep)) if s[0] != r[0] or s[1] != r[1]]
    assert mismatches == [], f"checkpoint misalignment at {mismatches}"
    assert mono is True


def test_full_stream_is_lossless_and_ordered():
    book = OrderBook(); src = []
    lines = []
    seq = 0
    for level in range(1, 11):          # 10 book ticks, EVERY=5 -> 2 checkpoints
        seq += 1
        ask = level % 2
        price = 100.0 + level * 0.01
        lines.append(bline(seq, ask, price, level))
        book.apply(ask, price, level, "R")
        if level % 5 == 0:
            src.append(D.book_snapshot(book))
    reader, rep, chart, mono, consumed = D.reconcile_stream(iter(lines), src, every=5)
    assert len(rep) == 2
    assert all(s[0] == r[0] and s[1] == r[1] for s, r in zip(src, rep))
    assert mono is True and consumed == 10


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
