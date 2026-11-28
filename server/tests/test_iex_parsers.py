#!/usr/bin/env python3
"""Regression test for the IEX DEEP parsers. It needs no capture files.

It builds a small synthetic IEX DEEP pcap covering the cases that have broken before, works out
the CSV the parsers *should* write (independently, in Python), and runs each parser binary on it:

  * trades (T) and price-level updates on both sides ('8' buy, '5' sell)
  * large prices: trades above $214,748.3648 (trades read all 8 bytes); price levels up to the
    4-byte limit the parsers support (KNOWN_ISSUES E6, kept by decision)
  * the Message ID column (KNOWN_ISSUES E1): running count of ALL IEX messages, skipped types included
  * event flags 0/1, size 0 -> record type Z, every sale-condition flag combination used
  * an 8-character symbol with no padding, symbols with '.', a skipped message type,
    an empty heartbeat packet, several messages per packet
  * a symbol filter file

Usage (from the repo root, after building):
  python server/tests/test_iex_parsers.py                    # every binary found in server/parsers/IEX/src
  python server/tests/test_iex_parsers.py --exe path/to/iex_parser_mt.exe
Exit code 0 = all passed.
"""
import argparse
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "parsers" / "IEX" / "src"

TRD_HEADER = "Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Size,Price,Trade ID,Sale Condition"
PRL_HEADER = "Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Price,Size,Record Type,Flag,ASK"


# ---- message builders (IEX DEEP / IEX-TP v1, little-endian) ----------------------------------
def sym8(s):
    return s.encode().ljust(8, b" ")[:8]

def trade(flags, ts, sym, size, price_raw, trade_id):
    return struct.pack("<cBq8sIqq", b"T", flags, ts, sym8(sym), size, price_raw, trade_id)   # 38 bytes

def prl(side, event_flags, ts, sym, size, price_raw):
    return struct.pack("<cBq8sIq", side, event_flags, ts, sym8(sym), size, price_raw)        # 30 bytes

def system_event(ts):
    return struct.pack("<cBq", b"S", ord("O"), ts)                                            # skipped type

def packet(ts_sec, ts_usec, send_time, first_seq, messages):
    body = b"".join(struct.pack("<H", len(m)) + m for m in messages)
    iex_hdr = struct.pack("<BBHIIHHqqq", 1, 0, 0x8004, 1, 42, len(body), len(messages), 0, first_seq, send_time)
    frame = bytes(14 + 20 + 8) + iex_hdr + body          # Ethernet + IPv4 + UDP headers, zero-filled
    return struct.pack("<IIII", ts_sec, ts_usec, len(frame), len(frame)) + frame


# ---- the test capture --------------------------------------------------------------------------
T0 = 1793718000
CASES = [  # (ts_sec, ts_usec, send_time, [messages])
    (T0, 123456, 1793717963000000001, [
        prl(b"8", 1, 1793717962999000001, "AAPL", 100, 2700000),          # $270.0000 buy
        prl(b"5", 1, 1793717962999000002, "AAPL", 0, 2701500),            # sell, size 0 -> Z
        trade(0x00, 1793717962999000003, "AAPL", 5, 2700500, 111),       # REGULAR_HOURS
    ]),
    (T0, 123457, 1793717963000000002, [system_event(1793717962999000004)]),   # skipped type, still counted
    (T0, 200000, 1793717963000000003, []),                                    # heartbeat: no messages
    (T0 + 1, 999999, 1793717964000000004, [
        prl(b"5", 0, 1793717963999000001, "BRK.A", 3, 1234567890),        # $123,456.7890
        trade(0xC0, 1793717963999000002, "BRK.A", 1, 7512340000, 222),   # $751,234 (8-byte trade price); SWEEP|EXTENDED
        prl(b"8", 1, 1793717963999000003, "ABCDEFGH", 7, 2000000000),     # 8-char symbol, $200,000.0000
        trade(0xA8, 1793717963999000004, "ABCDEFGH", 9, 15, 333),        # SWEEP|REGULAR|ODD_LOT|CROSS
        trade(0x50, 1793717963999000005, "BH.A", 2, 2147483600, 444),    # EXTENDED|TRADE_THROUGH_EXEMPT
        prl(b"8", 0, 1793717963999000006, "BH.A", 10, 2147483647),        # $214,748.3647: the 4-byte maximum
        prl(b"5", 1, 1793717963999000007, "BH.A", 11, 2147483600),        # $214,748.36, as BH.A on 2026-11-03
    ]),
]
# Enough extra packets to span several batches with a small --batch-bytes
for i in range(40):
    CASES.append((T0 + 2 + i, i, 1793717965000000000 + i, [
        prl(b"8" if i % 2 else b"5", i % 2, 1793717964000000000 + i, "MSFT", 100 + i, 5000000 + i),
        trade(0x20, 1793717964000000500 + i, "MSFT", 1 + i, 5000000 + i, 1000 + i),          # ODD_LOT
    ]))


def sale_conditions(f):
    out = []
    if f & 0x80: out.append("INTERMARKET_SWEEP")
    out.append("EXTENDED_HOURS" if f & 0x40 else "REGULAR_HOURS")
    if f & 0x20: out.append("ODD_LOT")
    if f & 0x10: out.append("TRADE_THROUGH_EXEMPT")
    if f & 0x08: out.append("SINGLE_PRICE_CROSS")
    return "|".join(out)


def build(path):
    """Write the pcap and return the expected (trd_rows, prl_rows), unfiltered."""
    pcap = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)   # classic microsecond pcap, Ethernet
    trd, prl_rows = [], []
    msg_id, seq = 0, 1
    for ts_sec, ts_usec, send, msgs in CASES:
        pcap += packet(ts_sec, ts_usec, send, seq, msgs)
        seq += len(msgs)
        cap = int((ts_sec * 1e9) + (ts_usec * 1e3))   # the parsers' exact double arithmetic
        for m in msgs:
            msg_id += 1
            t = m[:1]
            if t == b"T":
                _, flags, ts, s, size, price, tid = struct.unpack("<cBq8sIqq", m)
                sym = s.decode().split(" ")[0]
                trd.append((sym, f"{cap},{send},{msg_id},{ts},T,{sym},{size},{price * 1e-4:f},{tid},{sale_conditions(flags)}"))
            elif t in (b"8", b"5"):
                side, ev, ts, s, size, price = struct.unpack("<cBq8sIq", m)
                sym = s.decode().split(" ")[0]
                prl_rows.append((sym, f"{cap},{send},{msg_id},{ts},PRL,{sym},{price * 1e-4:f},{size},"
                                      f"{'Z' if size == 0 else 'R'},{ev},{'0' if side == b'8' else '1'}"))
    Path(path).write_bytes(pcap)
    return trd, prl_rows


def expected(rows, header, symbols):
    keep = [r for s, r in rows if symbols is None or s in symbols]
    return header + "\n" + "".join(r + "\n" for r in keep)


def run_case(exe, args, pcap, workdir, symbols_arg, symbols, trd, prl_rows):
    prefix = os.path.join(workdir, "out")
    for suffix in ("_trd.csv", "_prl.csv", ".txt"):
        try: os.remove(prefix + suffix)
        except FileNotFoundError: pass
    env = dict(os.environ, LOG_FILE_PATH=os.path.join(workdir, "logfile.log"))
    r = subprocess.run([str(exe), str(pcap), prefix, symbols_arg, *args], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        return f"exit code {r.returncode}: {r.stderr.strip()[:300]}"
    for suffix, rows, header in (("_trd.csv", trd, TRD_HEADER), ("_prl.csv", prl_rows, PRL_HEADER)):
        got = Path(prefix + suffix).read_bytes().decode()
        want = expected(rows, header, symbols)
        if got != want:
            g, w = got.splitlines(), want.splitlines()
            for i in range(max(len(g), len(w))):
                gl = g[i] if i < len(g) else "<missing>"
                wl = w[i] if i < len(w) else "<missing>"
                if gl != wl:
                    return f"{suffix} line {i + 1}:\n        got:  {gl}\n        want: {wl}"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exe", action="append", help="parser binary to test (repeatable); default: all built ones")
    a = ap.parse_args()

    ext = ".exe" if os.name == "nt" else ".out"   # this platform's binaries only
    exes = [Path(e).resolve() for e in a.exe] if a.exe else [
        p for n in ("iex_parser", "iex_parser_mt", "iex_parser_mt_native", "iex_parser_mt_pgo")
        for p in (SRC / (n + ext),) if p.exists()]
    if not exes:
        sys.exit("no parser binaries found; build them first (make release mt)")

    failures = total = 0
    with tempfile.TemporaryDirectory() as tmp:
        pcap = Path(tmp) / "synthetic.pcap"
        trd, prl_rows = build(pcap)
        symfile = Path(tmp) / "syms.txt"
        symfile.write_bytes(b"BRK.A\nABCDEFGH\nBH.A\n")
        crlf = Path(tmp) / "syms_crlf.txt"
        crlf.write_bytes(b"BRK.A\r\nABCDEFGH\r\nBH.A\r\n")
        filt = {"BRK.A", "ABCDEFGH", "BH.A"}
        print(f"synthetic capture: {len(CASES)} packets, {len(trd)} trades, {len(prl_rows)} price levels")

        for exe in exes:
            mt = "_mt" in exe.name
            variants = [([], "ALL", None)]
            if mt:
                for t in ("1", "4"):
                    for io in ("read", "mmap"):
                        for bb in ("4194304", "64"):
                            variants.append((["--threads", t, "--io", io, "--batch-bytes", bb], "ALL", None))
                variants.append((["--threads", "4", "--orig-decode"], "ALL", None))
                variants.append((["--threads", "4"], str(crlf), filt))       # CRLF symbol file (MT strips \r)
            variants.append(([], str(symfile), filt))
            for args, sym_arg, syms in variants:
                total += 1
                err = run_case(exe, args, pcap, tmp, sym_arg, syms, trd, prl_rows)
                label = f"{exe.name} {' '.join(args) or '(defaults)'} symbols={'ALL' if syms is None else Path(sym_arg).name}"
                if err:
                    failures += 1
                    print(f"FAIL  {label}\n      {err}")
                else:
                    print(f"ok    {label}")

    print(f"{total - failures}/{total} passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
