"""Tests for the Strategy Studio text-tick reader (the consumer side).

The reader must invert the writer (tools/csv_to_text_tick.py) exactly: a book it
rebuilds purely from wire bytes has to match a book built straight from the
source. That equivalence is the whole proof that the format is lossless, so it
is what these tests pin down.
"""
import os, sys, csv, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))                 # tools/
sys.path.insert(0, os.path.join(HERE, "..", "..", "backtester"))  # backtester/

from text_tick_reader import parse_line, ns_from_str, TradeTick, BookTick, TextTickReader
from csv_to_text_tick import ns_to_str, convert
from order_book import OrderBook


# ---- helpers ----------------------------------------------------------------
def book_line(pct, send, seq, ask, price, size, flag):
    """Build one P (book) wire line exactly as the converter would."""
    side = 2 if ask == 1 else 1
    is_partial = 1 if flag == 0 else 0
    return "%s,%s,%d,P,IEX,%d,%.6f,%d,,,,%d" % (
        ns_to_str(pct), ns_to_str(send), seq, side, float(price), int(size), is_partial)


def trade_line(pct, send, seq, price, size):
    return "%s,%s,%d,T,IEX,%.6f,%d" % (ns_to_str(pct), ns_to_str(send), seq, float(price), int(size))


# ---- parsing ----------------------------------------------------------------
def test_parse_trade_line():
    ev = parse_line(trade_line(1793710862443025920, 1793710825443008719, 61131, 324.99, 4))
    assert isinstance(ev, TradeTick)
    assert ev.seq == 61131 and ev.price == 324.99 and ev.size == 4
    assert ev.source_ns == 1793710825443008719


def test_parse_book_bid_and_ask():
    bid = parse_line(book_line(10, 20, 1, ask=0, price=100.0, size=5, flag=1))
    ask = parse_line(book_line(10, 20, 2, ask=1, price=100.1, size=7, flag=1))
    assert isinstance(bid, BookTick) and bid.is_ask == 0
    assert ask.is_ask == 1 and ask.price == 100.1 and ask.size == 7


def test_partial_flag_parsed():
    partial = parse_line(book_line(10, 20, 1, ask=0, price=100.0, size=5, flag=0))
    complete = parse_line(book_line(10, 20, 2, ask=0, price=100.0, size=5, flag=1))
    assert partial.is_partial == 1
    assert complete.is_partial == 0


def test_unknown_record_raises():
    try:
        parse_line("2026-11-03 13:00:25.000000000,2026-11-03 13:00:25.000000000,1,X,IEX,100,5")
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_short_lines_raise_valueerror_not_indexerror():
    """A truncated T or P line must be a ValueError (junk), not an IndexError from
    indexing past the end -- the error contract test_unknown_record_raises relies on."""
    for junk in (
        "2026-11-03 13:00:25.000000000,2026-11-03 13:00:25.000000000,5,P,IEX,2,100.0",  # P, 7 fields
        "2026-11-03 13:00:25.000000000,2026-11-03 13:00:25.000000000,5,T,IEX",           # T, 5 fields
    ):
        try:
            parse_line(junk)
            assert False, f"expected ValueError for {junk!r}"
        except ValueError:
            pass


# ---- timestamp round-trip ---------------------------------------------------
def test_ns_roundtrip():
    for ns in (1793710825443008719, 1_000_000_000, 1_000_000_007, 0, 1793711341530621647):
        assert ns_from_str(ns_to_str(ns)) == ns


# ---- book reconstruction ----------------------------------------------------
def test_reader_rebuilds_book_matches_source():
    # (pct, send, seq, ask, price, size, flag)
    events = [
        (10, 10, 1, 0, 324.98, 10, 1),   # bid 324.98 x10
        (11, 11, 2, 1, 325.02, 8, 1),    # ask 325.02 x8
        (12, 12, 3, 0, 324.99, 5, 0),    # bid 324.99 x5 (partial)
        (13, 13, 4, 1, 325.01, 3, 1),    # ask 325.01 x3
        (14, 14, 5, 0, 324.98, 0, 1),    # remove bid 324.98
        (15, 15, 6, 1, 325.02, 12, 1),   # resize ask 325.02 -> 12
    ]
    source = OrderBook()
    reader = TextTickReader()
    for pct, send, seq, ask, price, size, flag in events:
        source.apply(ask, float(price), int(size), "Z" if size == 0 else "R")
        reader.feed(book_line(pct, send, seq, ask, price, size, flag))
    assert reader.book.bids == source.bids
    assert reader.book.asks == source.asks
    assert reader.book.best_bid() == 324.99
    assert reader.book.best_ask() == 325.01
    assert reader.n_book == 6 and reader.n_trades == 0


def test_size_zero_removes_level():
    reader = TextTickReader()
    reader.feed(book_line(1, 1, 1, ask=0, price=100.0, size=5, flag=1))
    assert reader.book.best_bid() == 100.0
    reader.feed(book_line(2, 2, 2, ask=0, price=100.0, size=0, flag=1))
    assert reader.book.best_bid() is None


def test_reader_counts_trades_and_book():
    reader = TextTickReader()
    reader.feed(book_line(1, 1, 1, ask=0, price=100.0, size=5, flag=1))
    reader.feed(trade_line(2, 2, 2, 100.0, 3))
    reader.feed(trade_line(3, 3, 3, 100.0, 1))
    assert reader.n_book == 1 and reader.n_trades == 2
    assert reader.last_trade.size == 1


# ---- full round-trip through the actual converter ---------------------------
def test_full_converter_roundtrip():
    """Write a tiny PRL CSV, run the real converter, read it back, compare books."""
    rows = [
        # pct, send, mid, raw, price, size, rectype, flag, ask
        (100, 100, 1, 0, 324.98, 10, "R", 1, 0),
        (101, 101, 2, 0, 325.02, 8,  "R", 1, 1),
        (102, 102, 3, 0, 324.99, 5,  "R", 0, 0),
        (103, 103, 4, 0, 324.98, 0,  "Z", 1, 0),
    ]
    with tempfile.TemporaryDirectory() as d:
        prl = os.path.join(d, "prl.csv")
        trd = os.path.join(d, "trd.csv")
        out = os.path.join(d, "out.txt")
        with open(prl, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Packet Capture Time", "Send Time", "Message ID", "Raw Timestamp",
                        "Tick Type", "Symbol", "Price", "Size", "Record Type", "Flag", "ASK"])
            for pct, send, mid, raw, price, size, rt, flag, ask in rows:
                w.writerow([pct, send, mid, raw, "PRL", "AAPL", f"{price:.6f}", size, rt, flag, ask])
        with open(trd, "w", newline="") as f:
            csv.writer(f).writerow(["Packet Capture Time", "Send Time", "Message ID", "Raw Timestamp",
                                    "Tick Type", "Symbol", "Size", "Price", "Trade ID", "Sale Condition"])
        convert(trd, prl, out)

        source = OrderBook()
        for pct, send, mid, raw, price, size, rt, flag, ask in rows:
            source.apply(ask, float(price), int(size), rt)

        reader = TextTickReader()
        with open(out) as f:
            for line in f:
                reader.feed(line)
        assert reader.book.bids == source.bids
        assert reader.book.asks == source.asks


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
