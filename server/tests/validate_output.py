#!/usr/bin/env python3
"""Validate IEX parser output (<prefix>_trd.csv and <prefix>_prl.csv). Standard library only.

Streams both files in one pass with constant memory, so it works on full-day output (tens of GB).

Errors (exit code 1):
  * header differs from the parser's documented header
  * a row has a different number of fields than the header
  * Message ID is missing, not an integer, not strictly increasing within a file, or appears
    in both files (KNOWN_ISSUES E1)
  * Packet Capture Time goes backwards in feed order (within a file, or across both files in
    Message ID order)
  * Tick Type is not T (trades) or PRL (price levels); empty Symbol; Size not a non-negative
    integer; Price not a number; Record Type not Z for size 0 and R otherwise; Flag or ASK not 0/1;
    unknown sale-condition token; a negative Price (the symptom of a price-level price at or above
    $214,748.3648, which the parsers read from only 4 bytes: KNOWN_ISSUES E6)
  * --expect-trd / --expect-prl given and the row counts differ

Warnings (reported, exit code unaffected): prices of 0, or >= --price-warn (default 100000).

Usage:
  python server/tests/validate_output.py <prefix>            # checks <prefix>_trd.csv and <prefix>_prl.csv
  python server/tests/validate_output.py <prefix> --expect-trd 110672 --expect-prl 8644433
"""
import argparse
import heapq
import sys
import time

TRD_HEADER = "Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Size,Price,Trade ID,Sale Condition"
PRL_HEADER = "Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Price,Size,Record Type,Flag,ASK"
SALE_CONDITIONS = {"INTERMARKET_SWEEP", "EXTENDED_HOURS", "REGULAR_HOURS", "ODD_LOT",
                   "TRADE_THROUGH_EXEMPT", "SINGLE_PRICE_CROSS"}
MAX_ERRORS_SHOWN = 20


class Report:
    def __init__(self):
        self.errors = 0
        self.warnings = 0
        self.shown = 0

    def error(self, where, msg):
        self.errors += 1
        if self.shown < MAX_ERRORS_SHOWN:
            print(f"ERROR {where}: {msg}")
            self.shown += 1
            if self.shown == MAX_ERRORS_SHOWN:
                print("      (further errors counted, not shown)")


class FileStats:
    def __init__(self, name):
        self.name = name
        self.rows = 0
        self.symbols = set()
        self.first_id = self.last_id = None
        self.first_cap = self.last_cap = None
        self.price_warn = []      # (row number, symbol, price), first few only
        self.price_warn_count = 0


def rows(path, kind, header, rep, st, price_warn):
    """Yield (message_id, capture_time, path, line_no) for each valid row, checking row content."""
    ncols = header.count(",") + 1
    with open(path, "r", encoding="utf-8", newline="") as f:
        first = f.readline().rstrip("\r\n")
        if first != header:
            rep.error(f"{path}:1", f"header is\n      {first!r}\n      expected\n      {header!r}")
        prev_id = prev_cap = None
        for n, line in enumerate(f, start=2):
            line = line.rstrip("\r\n")
            c = line.split(",")
            where = f"{path}:{n}"
            if len(c) != ncols:
                rep.error(where, f"{len(c)} fields, header has {ncols}")
                continue
            st.rows += 1
            try:
                cap = int(c[0]); int(c[1]); mid = int(c[2]); int(c[3])
            except ValueError:
                rep.error(where, "Packet Capture Time, Send Time, Message ID and Raw Timestamp must be integers")
                continue
            if prev_id is not None and mid <= prev_id:
                rep.error(where, f"Message ID {mid} not greater than previous {prev_id}")
            if prev_cap is not None and cap < prev_cap:
                rep.error(where, f"Packet Capture Time {cap} goes backwards (previous {prev_cap})")
            prev_id, prev_cap = mid, cap
            if st.first_id is None:
                st.first_id, st.first_cap = mid, cap
            st.last_id, st.last_cap = mid, cap
            sym = c[5]
            if not sym:
                rep.error(where, "empty Symbol")
            st.symbols.add(sym)
            if kind == "trd":
                tick, size_s, price_s, cond = c[4], c[6], c[7], c[9]
                if tick != "T":
                    rep.error(where, f"Tick Type {tick!r}, expected 'T'")
                try:
                    int(c[8])
                except ValueError:
                    rep.error(where, f"Trade ID {c[8]!r} is not an integer")
                bad = [t for t in cond.split("|") if t not in SALE_CONDITIONS]
                if bad or not cond:
                    rep.error(where, f"Sale Condition {cond!r}")
            else:
                tick, price_s, size_s, rtype, flag, ask = c[4], c[6], c[7], c[8], c[9], c[10]
                if tick != "PRL":
                    rep.error(where, f"Tick Type {tick!r}, expected 'PRL'")
                if flag not in ("0", "1") or ask not in ("0", "1"):
                    rep.error(where, f"Flag {flag!r} / ASK {ask!r} must be 0 or 1")
            if not size_s.isdigit():
                rep.error(where, f"Size {size_s!r} is not a non-negative integer")
                size = None
            else:
                size = int(size_s)
            if kind == "prl" and size is not None:
                want = "Z" if size == 0 else "R"
                if rtype != want:
                    rep.error(where, f"Record Type {rtype!r} with Size {size}, expected {want!r}")
            try:
                price = float(price_s)
            except ValueError:
                rep.error(where, f"Price {price_s!r} is not a number")
                continue
            if price < 0:
                rep.error(where, f"negative Price {price_s} for {sym} (a price level of $214,748.3648 or more? KNOWN_ISSUES E6)")
            elif price == 0 or price >= price_warn:
                st.price_warn_count += 1
                if len(st.price_warn) < 3:
                    st.price_warn.append((n, sym, price_s))
            yield mid, cap, path, n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prefix", help="output prefix given to the parser (files <prefix>_trd.csv, <prefix>_prl.csv)")
    ap.add_argument("--expect-trd", type=int, help="expected number of trade rows (e.g. from the parser summary)")
    ap.add_argument("--expect-prl", type=int, help="expected number of price-level rows")
    ap.add_argument("--price-warn", type=float, default=100000.0, help="warn on prices at or above this (default 100000)")
    a = ap.parse_args()

    t0 = time.time()
    rep = Report()
    trd_path, prl_path = a.prefix + "_trd.csv", a.prefix + "_prl.csv"
    st_t, st_p = FileStats(trd_path), FileStats(prl_path)
    try:
        streams = [rows(trd_path, "trd", TRD_HEADER, rep, st_t, a.price_warn),
                   rows(prl_path, "prl", PRL_HEADER, rep, st_p, a.price_warn)]
        # Both files are in Message ID order, so a merge gives the original feed order:
        # IDs must never repeat across files, and capture time must never go backwards.
        prev = None
        for mid, cap, path, n in heapq.merge(*streams):
            if prev is not None:
                if mid == prev[0]:
                    rep.error(f"{path}:{n}", f"Message ID {mid} also used at {prev[2]}:{prev[3]}")
                if cap < prev[1]:
                    rep.error(f"{path}:{n}", f"Packet Capture Time {cap} earlier than message {prev[0]} "
                                             f"({prev[2]}:{prev[3]}), which comes before it in feed order")
            prev = (mid, cap, path, n)
    except FileNotFoundError as e:
        print(f"ERROR: {e}")
        sys.exit(1)

    for st, expect in ((st_t, a.expect_trd), (st_p, a.expect_prl)):
        if expect is not None and st.rows != expect:
            rep.error(st.name, f"{st.rows} rows, expected {expect}")

    for st in (st_t, st_p):
        ids = f"Message ID {st.first_id}..{st.last_id}" if st.rows else "no rows"
        print(f"{st.name}: {st.rows:,} rows, {len(st.symbols):,} symbols, {ids}")
        if st.price_warn_count:
            rep.warnings += st.price_warn_count
            ex = ", ".join(f"line {n} {s} {p}" for n, s, p in st.price_warn)
            print(f"  WARNING: {st.price_warn_count:,} prices of 0 or >= {a.price_warn:g} (e.g. {ex})")
    print(f"{'PASS' if rep.errors == 0 else 'FAIL'}: {rep.errors:,} errors, {rep.warnings:,} warnings "
          f"({time.time() - t0:.1f} s)")
    sys.exit(1 if rep.errors else 0)


if __name__ == "__main__":
    main()
