"""Consumer side of the Strategy Studio integration seam.

Parses SS text-tick lines back into typed events and rebuilds the L2 order book,
modeling SS's TextTickReader / DepthUpdateByPrice ingest. It reads **only the
wire bytes** — it never touches the source CSVs — so a book it reconstructs
matching the source book is proof the text-tick serialization is lossless.

Wire format (matches tools/csv_to_text_tick.py and FIN556 group_01):
    Trade: COLLECTION,SOURCE,SEQ,T,IEX,PRICE,SIZE
    Book:  COLLECTION,SOURCE,SEQ,P,IEX,SIDE,PRICE,SIZE,,,,IS_PARTIAL
           SIDE 1=bid, 2=ask.  IS_PARTIAL 1 = more pieces coming, 0 = complete.

For IEX DEEP the book update is an absolute size-at-price: size 0 removes the
level, size > 0 sets it. That is exactly OrderBook.apply's contract, so the
reader stays a thin, honest inverse of the writer.
"""
from __future__ import annotations
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backtester"))
from order_book import OrderBook  # noqa: E402


def ns_from_str(s: str) -> int:
    """'YYYY-MM-DD HH:MM:SS.fffffffff' (UTC) -> epoch nanoseconds.

    Exact inverse of csv_to_text_tick.ns_to_str.
    """
    date_part, _, frac = s.partition(".")
    dt = datetime.strptime(date_part, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return int(dt.timestamp()) * 1_000_000_000 + int((frac + "000000000")[:9])


@dataclass
class TradeTick:
    collection_ns: int
    source_ns: int
    seq: int
    price: float
    size: int


@dataclass
class BookTick:
    collection_ns: int
    source_ns: int
    seq: int
    is_ask: int   # 0 = bid, 1 = ask
    price: float
    size: int
    is_partial: int


def parse_line(line: str):
    """Parse one text-tick line into a TradeTick or BookTick. Raises on junk."""
    f = line.rstrip("\n").split(",")
    if len(f) < 4:
        raise ValueError(f"short text-tick line: {line!r}")
    rtype = f[3]
    if rtype == "T":                       # COLLECTION,SOURCE,SEQ,T,IEX,PRICE,SIZE
        if len(f) < 7:                     # guard before indexing, so a truncated
            raise ValueError(f"short trade line: {line!r}")   # line is ValueError,
        return TradeTick(ns_from_str(f[0]), ns_from_str(f[1]), int(f[2]),
                         float(f[5]), int(f[6]))
    if rtype == "P":                       # ...,P,IEX,SIDE,PRICE,SIZE,,,,IS_PARTIAL
        if len(f) < 12:                    # not an IndexError from f[11] below.
            raise ValueError(f"short book line: {line!r}")
        is_ask = 1 if int(f[5]) == 2 else 0
        return BookTick(ns_from_str(f[0]), ns_from_str(f[1]), int(f[2]),
                        is_ask, float(f[6]), int(f[7]), int(f[11]))
    raise ValueError(f"unknown record type {rtype!r} in line: {line!r}")


class TextTickReader:
    """Stateful consumer: feed it text-tick lines, it maintains the L2 book."""

    def __init__(self):
        self.book = OrderBook()
        self.n_trades = 0
        self.n_book = 0
        self.last_trade: TradeTick | None = None
        self.last_seq: int | None = None

    def feed(self, line: str):
        """Apply one wire line. Blank lines are ignored. Returns the event or None."""
        if not line.strip():
            return None
        ev = parse_line(line)
        self.last_seq = ev.seq
        if isinstance(ev, TradeTick):
            self.n_trades += 1
            self.last_trade = ev
        else:
            self.n_book += 1
            # size 0 removes the level (DEEP absolute-size semantics); else set.
            self.book.apply(ev.is_ask, ev.price, ev.size, "R")
        return ev
