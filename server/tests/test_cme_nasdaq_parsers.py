#!/usr/bin/env python3
"""Regression test for the CME and NASDAQ parsers. It needs no capture files.

It builds small synthetic captures and checks every output row against rows written out by
hand below, at several thread counts and batch sizes (tiny batches force many batch
boundaries through the reorder and merge logic).

NASDAQ (ITCH 5.0 over MoldUDP64), two input files read as one stream:
  * file 1: nanosecond pcap with a VLAN tag; file 2: microsecond pcap without one
  * add (A, F), execute (E), execute with price (C), cancel (X), delete (D), replace (U: two
    level rows, flag 0 then 1), hidden trade (P), cross (Q), broken trade (B, not written)
  * an execution for an unknown order, a stock with no directory message, a skipped type
  * a heartbeat, a non-feed UDP packet (ignored), a sequence gap, a new session (books reset)
  * symbol filter with a CRLF file
CME (MDP 3.0):
  * instrument definitions (future 54, spread 56) give the names; --no-def-scan and --secdef
  * book entries: bid/offer, implied, change, delete, book reset (J), null size, an unnamed
    instrument, EndOfEvent -> Flag on the last entry only
  * trade summaries: aggressor sides, a trade cancel (DELETE), null order count, negative price
  * another SBE schema in the same packet (counted, not decoded), a DHCP packet (ignored),
    a missing packet on one channel, two channels
  * symbol filter by name and by SecurityID
Both, input paths (PcapInput): .pcap.zst input (zero-copy batches, the copying fallbacks)
and --io mmap / read. The .zst files are padded with about 9 MB of non-UDP filler records,
so records straddle the decompressor's 4 MiB chunks and get joined up by the reader, plus
one 100 KB record, longer than the join headroom, which switches the file to copying. The
same bytes are also written as seekable .zst (several frames plus a seek table, as
make_seekable writes them), with frames ending on record boundaries (the loaders find the
records) and frames cut anywhere (the reader finds them). NASDAQ also runs with no indexer
threads and with one. The .zst checks need the zstd command (or the zstandard Python
module); without it they skip.

Usage (from the repo root, after building both parsers):
  python server/tests/test_cme_nasdaq_parsers.py
  python server/tests/test_cme_nasdaq_parsers.py --cme path/to/cme_parser_mt --nasdaq path/to/nasdaq_parser_mt
Exit code 0 = all passed.
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARSERS = HERE.parent / "parsers"
EXT = ".exe" if os.name == "nt" else ".out"


# ---- network framing -------------------------------------------------------------------------
def frame(payload, dst_ip=(233, 54, 12, 111), dport=26477, vlan=False):
    eth = bytes(6) + bytes(6) + ((b"\x81\x00\x00\x64") if vlan else b"") + b"\x08\x00"
    udp = struct.pack(">HHHH", 40000, dport, 8 + len(payload), 0)
    ip = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(udp) + len(payload), 0, 0x4000, 32, 17, 0,
                     bytes((10, 0, 0, 1)), bytes(dst_ip))
    return eth + ip + udp + payload


def pcap(path, records, nsec):
    """records: list of (capture_time_ns, frame)."""
    with open(path, "wb") as f:
        f.write(struct.pack("<IHHiIII", 0xa1b23c4d if nsec else 0xa1b2c3d4, 2, 4, 0, 0, 262144, 1))
        for t, fr in records:
            sec, frac = divmod(t, 10**9)
            if not nsec:
                frac //= 1000
            f.write(struct.pack("<IIII", sec, frac, len(fr), len(fr)) + fr)


DHCP = frame(bytes(300), dst_ip=(255, 255, 255, 255), dport=67)


# =============================================================================================
# NASDAQ ITCH 5.0
# =============================================================================================
MIDNIGHT = 1741064400 * 10**9           # 2025-03-04 00:00 US Eastern (EST) in UTC ns
OPEN = 34200 * 10**9                     # 09:30:00 ET, ns after midnight
CAP0 = MIDNIGHT + OPEN + 150_000         # capture times: 150 us after the message time


def hdr(t, locate, ts):
    return struct.pack(">cHH", t, locate, 0) + ts.to_bytes(6, "big")


def sym8(s):
    return s.encode().ljust(8, b" ")


def R(loc, name, ts):        return hdr(b"R", loc, ts) + sym8(name) + b"Q" + b"N" + struct.pack(">I", 100) + b"N" + b"C" + b"  " + b"P" + b"N" + b"N" + b"1" + b"N" + struct.pack(">I", 0) + b"N"
def S(ts):                   return hdr(b"S", 0, ts) + b"Q"
def A(loc, ref, side, sh, px, stock, ts):   return hdr(b"A", loc, ts) + struct.pack(">Qc I8sI", ref, side, sh, sym8(stock), px)
def F(loc, ref, side, sh, px, stock, ts):   return hdr(b"F", loc, ts) + struct.pack(">QcI8sI4s", ref, side, sh, sym8(stock), px, b"MPID")
def E(loc, ref, sh, match, ts):             return hdr(b"E", loc, ts) + struct.pack(">QIQ", ref, sh, match)
def C(loc, ref, sh, match, pr, px, ts):     return hdr(b"C", loc, ts) + struct.pack(">QIQcI", ref, sh, match, pr, px)
def X(loc, ref, sh, ts):                    return hdr(b"X", loc, ts) + struct.pack(">QI", ref, sh)
def D(loc, ref, ts):                        return hdr(b"D", loc, ts) + struct.pack(">Q", ref)
def U(loc, ref, new, sh, px, ts):           return hdr(b"U", loc, ts) + struct.pack(">QQII", ref, new, sh, px)
def P(loc, side, sh, stock, px, match, ts): return hdr(b"P", loc, ts) + struct.pack(">QcI8sIQ", 0, side, sh, sym8(stock), px, match)
def Q(loc, sh, stock, px, match, ct, ts):   return hdr(b"Q", loc, ts) + struct.pack(">Q8sIQc", sh, sym8(stock), px, match, ct)
def B(loc, match, ts):                      return hdr(b"B", loc, ts) + struct.pack(">Q", match)
def I(loc, ts):                             return hdr(b"I", loc, ts) + bytes(39)   # NOII: a type the parser skips


def mold(session, seq, msgs):
    body = b"".join(struct.pack(">H", len(m)) + m for m in msgs)
    count = len(msgs) if msgs else 0
    return session.encode() + struct.pack(">QH", seq, count) + body


def ts(k):
    return OPEN + k * 1000   # message k's ITCH timestamp


def nasdaq_capture(d):
    s1, s2 = "TESTSESS01", "TESTSESS02"
    f1 = [
        (CAP0 + ts(1) - OPEN, frame(mold(s1, 1, [S(ts(1)), R(1, "AAPL", ts(1)), R(2, "MSFT", ts(1)), R(3, "ZVZZT", ts(1))]), vlan=True)),
        (CAP0 + ts(2) - OPEN, frame(mold(s1, 5, [A(1, 100, b"B", 100, 1895000, "AAPL", ts(2)),
                                                  A(1, 101, b"B", 50, 1895000, "AAPL", ts(3)),
                                                  F(2, 200, b"S", 300, 4001234, "MSFT", ts(4))]), vlan=True)),
        (CAP0 + ts(5) - OPEN, frame(mold(s1, 8, []), vlan=True)),                      # heartbeat
        (CAP0 + ts(5) - OPEN + 1, DHCP),                                              # not the feed
        (CAP0 + ts(6) - OPEN, frame(mold(s1, 8, [E(1, 100, 40, 9001, ts(6)),
                                                  C(2, 200, 100, 9002, b"Y", 4002000, ts(7)),
                                                  X(1, 101, 50, ts(8))]), vlan=True)),
        (CAP0 + ts(9) - OPEN, frame(mold(s1, 11, [U(1, 100, 102, 70, 1896000, ts(9)), D(2, 200, ts(10))]), vlan=True)),
        (CAP0 + ts(11) - OPEN, frame(mold(s1, 13, [P(3, b"S", 25, "ZVZZT", 100100, 9003, ts(11)),
                                                   Q(1, 1000, "AAPL", 1897000, 9004, b"O", ts(12)),
                                                   B(1, 9001, ts(13)),
                                                   E(1, 999, 1, 9005, ts(14)),            # unknown order
                                                   A(7, 500, b"B", 1, 50000, "NODIR", ts(15))]), vlan=True)),
    ]
    f2 = [   # microsecond pcap, no VLAN; capture times must be whole microseconds
        (MIDNIGHT + ts(16) + 151_000, frame(mold(s1, 20, [A(1, 103, b"S", 10, 1900000, "AAPL", ts(16)), I(1, ts(17))]))),  # 18-19 missing
        (MIDNIGHT + ts(18) + 152_000, frame(mold(s2, 1, [R(1, "TSLA", ts(18)), A(1, 100, b"B", 5, 2500000, "TSLA", ts(19))]))),
        (MIDNIGHT + ts(20) + 153_000, frame(mold(s2, 3, [E(1, 103, 1, 9006, ts(20)), D(1, 100, ts(21))]))),
    ]
    pcap(d / "itch_1.pcap", f1, nsec=True)
    pcap(d / "itch_2.pcap", f2, nsec=False)
    (d / "itch.lst").write_text(f"{d / 'itch_1.pcap'}\n{d / 'itch_2.pcap'}\n")


def nasdaq_expected():
    """Rows written out by hand: (packet index, message id, ts index, fields...)."""
    cap1 = lambda k: CAP0 + ts(k) - OPEN
    cap2 = {16: MIDNIGHT + ts(16) + 151_000, 18: MIDNIGHT + ts(18) + 152_000, 20: MIDNIGHT + ts(20) + 153_000}

    def pre(cap, msg_id, k):
        return f"{cap},{MIDNIGHT + ts(k)},{msg_id},{ts(k)},"
    trd = [  # (symbol for the filter, row)
        ("AAPL", pre(cap1(6), 8, 6) + "E,AAPL,40,189.5000,9001,EXECUTED,B"),
        ("MSFT", pre(cap1(6), 9, 7) + "C,MSFT,100,400.2000,9002,EXECUTED_WITH_PRICE|PRINTABLE,S"),
        ("ZVZZT", pre(cap1(11), 13, 11) + "P,ZVZZT,25,10.0100,9003,NON_DISPLAYED,S"),
        ("AAPL", pre(cap1(11), 14, 12) + "Q,AAPL,1000,189.7000,9004,CROSS_OPENING,"),
    ]
    prl = [
        ("AAPL", pre(cap1(2), 5, 2) + "A,AAPL,189.5000,100,R,1,0,1"),
        ("AAPL", pre(cap1(2), 6, 3) + "A,AAPL,189.5000,150,R,1,0,2"),
        ("MSFT", pre(cap1(2), 7, 4) + "F,MSFT,400.1234,300,R,1,1,1"),
        ("AAPL", pre(cap1(6), 8, 6) + "E,AAPL,189.5000,110,R,1,0,2"),
        ("MSFT", pre(cap1(6), 9, 7) + "C,MSFT,400.1234,200,R,1,1,1"),
        ("AAPL", pre(cap1(6), 10, 8) + "X,AAPL,189.5000,60,R,1,0,1"),
        ("AAPL", pre(cap1(9), 11, 9) + "U,AAPL,189.5000,0,Z,0,0,0"),
        ("AAPL", pre(cap1(9), 11, 9) + "U,AAPL,189.6000,70,R,1,0,1"),
        ("MSFT", pre(cap1(9), 12, 10) + "D,MSFT,400.1234,0,Z,1,1,0"),
        ("NODIR", pre(cap1(11), 17, 15) + "A,NODIR,5.0000,1,R,1,0,1"),
        ("AAPL", pre(cap2[16], 20, 16) + "A,AAPL,190.0000,10,R,1,1,1"),
        ("TSLA", pre(cap2[18], 2, 19) + "A,TSLA,250.0000,5,R,1,0,1"),
        ("TSLA", pre(cap2[20], 4, 21) + "D,TSLA,250.0000,0,Z,1,0,0"),
    ]
    summary = ["unknown order refs 2", "no-directory messages 1", "broken trades (not written) 1",
               "missing messages 2", "session changes 1", "other frames 1"]
    return trd, prl, summary


# =============================================================================================
# CME MDP 3.0
# =============================================================================================
NULL_I32 = 2**31 - 1
NULL_PX = 2**63 - 1
T_CME = 1739506200 * 10**9   # 2025-02-14 04:10 UTC


def sbe(template, schema, block, groups=b"", version=13):
    body = block + groups
    return struct.pack("<HHHHH", 10 + len(body), len(block), template, schema, version) + body


def definition(template, block_len, symbol, secid):
    block = bytearray(block_len)
    block[35:55] = symbol.encode().ljust(20, b"\0")
    block[55:59] = struct.pack("<i", secid)
    return sbe(template, 1, bytes(block))


def book46(transact, mei, entries):
    """entries: (px, size, secid, rpt, orders, level, action, type)"""
    g = struct.pack("<HB", 32, len(entries))
    for px, size, sid, rpt, orders, level, action, typ in entries:
        g += struct.pack("<qiiIiBBcii", px, size, sid, rpt, orders, level, action, typ, NULL_I32, 0)[:32]
    g += struct.pack("<H5xB", 24, 0)   # empty NoOrderIDEntries group
    return sbe(46, 1, struct.pack("<QBxx", transact, mei), g)


def trade48(transact, mei, entries):
    """entries: (px, size, secid, rpt, orders, aggressor, action, trade_id)"""
    g = struct.pack("<HB", 32, len(entries))
    for px, size, sid, rpt, orders, aggr, action, tid in entries:
        g += struct.pack("<qiiIiBBIxx", px, size, sid, rpt, orders, aggr, action, tid)
    g += struct.pack("<H5xB", 16, 0)
    return sbe(48, 1, struct.pack("<QBxx", transact, mei), g)


def mdp(seq, send, msgs, port=14310):
    return frame(struct.pack("<IQ", seq, send) + b"".join(msgs), dst_ip=(224, 0, 31, 1), dport=port)


def px9(v):
    return round(v * 10**9)


def cme_capture(d):
    t = lambda k: T_CME + k * 1_000_000   # capture times
    s = lambda k: T_CME + k * 1_000_000 - 20_000   # sending times
    x = lambda k: T_CME + k * 1_000_000 - 50_000   # transact times
    other = sbe(348, 5, bytes(20), version=8)   # another schema (counted, not decoded)
    recs = [
        (t(1), mdp(1, s(1), [definition(54, 224, "ESH5", 1001), definition(56, 255, "ESH5-ESM5", 2002)])),
        (t(2), mdp(2, s(2), [book46(x(2), 0x80, [(px9(6000.25), 10, 1001, 1, 3, 1, 0, b"0"),
                                                  (px9(6000.5), 5, 1001, 2, 2, 1, 0, b"1")])])),
        (t(3), mdp(3, s(3), [trade48(x(3), 0x01, [(px9(6000.5), 2, 1001, 3, 2, 1, 0, 77)]),
                             book46(x(3), 0x80, [(px9(6000.5), 3, 1001, 4, 1, 1, 1, b"1"),
                                                 (px9(-1.5), 7, 2002, 1, NULL_I32, 1, 0, b"E")])])),
        (t(4), mdp(4, s(4), [other, book46(x(4), 0x80, [(NULL_PX, NULL_I32, 1001, 5, NULL_I32, 0, 0, b"J"),
                                                        (px9(123), NULL_I32, 3003, 9, 1, 2, 0, b"1")])])),
        (t(5), DHCP),
        (t(6), mdp(6, s(6), [trade48(x(6), 0x81, [(px9(6000.25), 1, 1001, 10, 1, 2, 2, 78),
                                                  (px9(-1.5), 4, 2002, 2, NULL_I32, 0, 0, 79)])])),   # seq 5 missing
        (t(7), mdp(100, s(7), [book46(x(7), 0x80, [(px9(6000.25), 0, 1001, 6, 0, 1, 2, b"0")])], port=14311)),
    ]
    pcap(d / "cme.pcap", recs, nsec=True)
    exp_trd = [
        (1001, f"{t(3)},{s(3)},4,{x(3)},T,ESH5,2,6000.5,77,BUY_AGGRESSOR,1001,2,3"),
        (1001, f"{t(6)},{s(6)},8,{x(6)},T,ESH5,1,6000.25,78,SELL_AGGRESSOR|DELETE,1001,1,10"),
        (2002, f"{t(6)},{s(6)},8,{x(6)},T,ESH5-ESM5,4,-1.5,79,NO_AGGRESSOR,2002,,2"),
    ]
    exp_prl = [
        (1001, f"{t(2)},{s(2)},3,{x(2)},PRL,ESH5,6000.25,10,N,0,0,1001,1,3,O,1"),
        (1001, f"{t(2)},{s(2)},3,{x(2)},PRL,ESH5,6000.5,5,N,1,1,1001,1,2,O,2"),
        (1001, f"{t(3)},{s(3)},5,{x(3)},PRL,ESH5,6000.5,3,C,0,1,1001,1,1,O,4"),
        (2002, f"{t(3)},{s(3)},5,{x(3)},PRL,ESH5-ESM5,-1.5,7,N,1,0,2002,1,,I,1"),
        (1001, f"{t(4)},{s(4)},7,{x(4)},RESET,ESH5,0,0,J,0,0,1001,0,0,O,5"),
        (3003, f"{t(4)},{s(4)},7,{x(4)},PRL,3003,123,,N,1,1,3003,2,1,O,9"),
        (1001, f"{t(7)},{s(7)},9,{x(7)},PRL,ESH5,6000.25,0,D,1,0,1001,1,0,O,6"),
    ]
    summary = ["Channels: 2", "missing packets: 1", "non-MDP UDP packets: 1", "other schemas 1"]
    return exp_trd, exp_prl, summary


# =============================================================================================
NASDAQ_TRD = "Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Size,Price,Trade ID,Sale Condition,Side"
NASDAQ_PRL = "Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Price,Size,Record Type,Flag,ASK,Num Orders"
CME_TRD = "Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Size,Price,Trade ID,Sale Condition,Security ID,Num Orders,Rpt Seq"
CME_PRL = "Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Price,Size,Record Type,Flag,ASK,Security ID,Price Level,Num Orders,Book,Rpt Seq"


# ---- .zst inputs --------------------------------------------------------------------------------
def padded_raw(src):
    """src (a classic pcap) with non-UDP filler records (ARP, which both parsers skip) after
    every record: about 9 MB in all, in odd sizes, so records straddle the decompressor's 4 MiB
    chunks, plus one 100 KB record."""
    data = Path(src).read_bytes()
    recs, off = [], 24
    while off + 16 <= len(data):
        n = struct.unpack_from("<I", data, off + 8)[0]
        recs.append(data[off:off + 16 + n])
        off += 16 + n
    per_gap = max(1, (9 << 20) // (1013 * len(recs)))
    out = [data[:24]]
    for i, r in enumerate(recs):
        out.append(r)
        ts = r[:8]
        sizes = [1013 + (k * 37) % 400 for k in range(per_gap)] + ([100000] if i == 2 else [])
        for size in sizes:
            fr = b"\xff" * 6 + bytes(6) + b"\x08\x06" + bytes(size - 14)
            out.append(ts + struct.pack("<II", size, size) + fr)
    return b"".join(out)


def zst(raw):
    """raw as one zstd frame; None if neither the zstandard module nor the zstd command exists."""
    try:
        import zstandard
        return zstandard.ZstdCompressor(level=1).compress(raw)
    except ImportError:
        pass
    z = shutil.which("zstd")
    if not z:
        return None
    r = subprocess.run([z, "-q", "-c", "-1"], input=raw, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def padded_zst(src, dst):
    """padded_raw(src) as a .pcap.zst file. False if zstd isn't available."""
    z = zst(padded_raw(src))
    if z is None:
        return False
    Path(dst).write_bytes(z)
    return True


def padded_seekable(src, dst, frame_bytes, aligned):
    """padded_raw(src) as a seekable .zst: frames of about frame_bytes, ending on pcap record
    boundaries if aligned (as make_seekable cuts them) or anywhere, then the seek table."""
    raw = padded_raw(src)
    cuts, start, rec = [], 0, 24
    while start < len(raw):
        end = min(start + frame_bytes, len(raw))
        if aligned and end < len(raw):
            while rec + 16 <= end and rec + 16 + struct.unpack_from("<I", raw, rec + 8)[0] <= end:
                rec += 16 + struct.unpack_from("<I", raw, rec + 8)[0]
            if start < rec < end:
                end = rec
        cuts.append((start, end))
        start = end
    out, table = [], []
    for a, b in cuts:
        z = zst(raw[a:b])
        if z is None:
            return False
        out.append(z)
        table.append(struct.pack("<II", len(z), b - a))
    body = b"".join(table) + struct.pack("<IBI", len(cuts), 0, 0x8F92EAB1)
    out.append(struct.pack("<II", 0x184D2A5E, len(body)) + body)
    Path(dst).write_bytes(b"".join(out))
    return True


def run(exe, args, workdir, expect_trd, expect_prl, summary):
    prefix = str(workdir / "out")
    r = subprocess.run([str(exe), *args[:1], prefix, *args[1:]], capture_output=True, text=True)
    if r.returncode != 0:
        return f"exit {r.returncode}: {r.stderr.strip()}"
    for kind, want in (("trd", expect_trd), ("prl", expect_prl)):
        got = Path(f"{prefix}_{kind}.csv").read_bytes().decode()
        want_text = "\n".join(want) + "\n"
        if got != want_text:
            g, w = got.splitlines(), want_text.splitlines()
            for i in range(max(len(g), len(w))):
                if i >= len(g) or i >= len(w) or g[i] != w[i]:
                    return (f"{kind} line {i + 1} differs:\n      got:  {g[i] if i < len(g) else '<missing>'}\n"
                            f"      want: {w[i] if i < len(w) else '<missing>'}")
    for s in summary:
        if s not in r.stdout:
            return f"summary lacks '{s}':\n{r.stdout}"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cme", default=str(PARSERS / "CME" / "src" / f"cme_parser_mt{EXT}"))
    ap.add_argument("--nasdaq", default=str(PARSERS / "NASDAQ_ITCH" / "src" / f"nasdaq_parser_mt{EXT}"))
    a = ap.parse_args()
    failures = total = 0
    variants = [[], ["--threads", "1"], ["--threads", "2"], ["--threads", "3"], ["--threads", "8"],
                ["--threads", "4", "--batch-bytes", "64"], ["--threads", "2", "--batch-bytes", "200", "--pool", "3"]]

    def check(label, err):
        nonlocal failures, total
        total += 1
        print(("PASS " if err is None else "FAIL ") + label)
        if err:
            print("     " + err)
            failures += 1

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        if Path(a.nasdaq).exists():
            nasdaq_capture(d)
            trd, prl, summary = nasdaq_expected()
            header_t, header_p = [NASDAQ_TRD], [NASDAQ_PRL]
            # NASDAQ only: shards move between workers at every batch (64-byte batches), and the fixed split
            nasdaq_variants = variants + [["--threads", "3", "--batch-bytes", "64", "--rebalance-batches", "1"],
                                          ["--threads", "4", "--batch-bytes", "200", "--rebalance-batches", "1", "--pool", "4"],
                                          ["--threads", "2", "--rebalance-batches", "0"]]
            for v in nasdaq_variants:
                check(f"nasdaq ALL {' '.join(v) or '(defaults)'}",
                      run(a.nasdaq, ["@" + str(d / "itch.lst"), "ALL", *v], d,
                          header_t + [r for _, r in trd], header_p + [r for _, r in prl], summary))
            (d / "syms.txt").write_bytes(b"MSFT\r\nTSLA\r\n")
            for v in variants[:3]:
                keep = {"MSFT", "TSLA"}
                check(f"nasdaq syms.txt (CRLF) {' '.join(v) or '(defaults)'}",
                      run(a.nasdaq, ["@" + str(d / "itch.lst"), str(d / "syms.txt"), *v], d,
                          header_t + [r for s, r in trd if s in keep], header_p + [r for s, r in prl if s in keep], []))
            check("nasdaq single file + mergers 1", run(a.nasdaq, [str(d / "itch_1.pcap"), "ALL", "--mergers", "1", "--threads", "3"], d,
                  header_t + [r for _, r in trd], header_p + [r for _, r in prl[:10]], []))
            all_rows = (header_t + [r for _, r in trd], header_p + [r for _, r in prl])
            for v in [["--io", "mmap"], ["--io", "mmap", "--threads", "3", "--batch-bytes", "64", "--rebalance-batches", "1"],
                      ["--io", "read", "--threads", "2"]]:
                check(f"nasdaq ALL {' '.join(v)}", run(a.nasdaq, ["@" + str(d / "itch.lst"), "ALL", *v], d, *all_rows, summary))
            if padded_zst(d / "itch_1.pcap", d / "itch_1.pcap.zst") and padded_zst(d / "itch_2.pcap", d / "itch_2.pcap.zst"):
                (d / "itch_zst.lst").write_text(f"{d / 'itch_1.pcap.zst'}\n{d / 'itch_2.pcap.zst'}\n")
                for v in [[], ["--threads", "4", "--batch-bytes", "4096", "--rebalance-batches", "1"], ["--zstd-threads", "1", "--pool", "3"],
                          ["--io", "read"], ["--zstd-threads", "0"]]:
                    check(f"nasdaq .zst padded {' '.join(v) or '(defaults)'}",
                          run(a.nasdaq, ["@" + str(d / "itch_zst.lst"), "ALL", *v], d, *all_rows, []))
                for name, fb, al, v in [("aligned 6 MB", 6 << 20, True, []),
                                        ("aligned 1 MB", 1 << 20, True, ["--threads", "4", "--batch-bytes", "4096", "--rebalance-batches", "1", "--zstd-threads", "3"]),
                                        ("unaligned 700 KB", 700000, False, ["--zstd-threads", "8", "--indexers", "1"]),
                                        ("unaligned 700 KB", 700000, False, ["--batch-bytes", "64", "--zstd-threads", "2", "--indexers", "0"])]:
                    for k in (1, 2):
                        padded_seekable(d / f"itch_{k}.pcap", d / f"itch_{k}s.pcap.zst", fb, al)
                    (d / "itch_seek.lst").write_text(f"{d / 'itch_1s.pcap.zst'}\n{d / 'itch_2s.pcap.zst'}\n")
                    check(f"nasdaq seekable .zst {name} {' '.join(v) or '(defaults)'}",
                          run(a.nasdaq, ["@" + str(d / "itch_seek.lst"), "ALL", *v], d, *all_rows, []))
            else:
                print("SKIP nasdaq .zst: no zstd command or zstandard module")
            for v in [["--indexers", "0"], ["--indexers", "1", "--threads", "5", "--batch-bytes", "64"], ["--indexers", "6", "--threads", "2"]]:
                check(f"nasdaq ALL {' '.join(v)}", run(a.nasdaq, ["@" + str(d / "itch.lst"), "ALL", *v], d, *all_rows, summary))
        else:
            print(f"SKIP nasdaq: {a.nasdaq} not built")

        if Path(a.cme).exists():
            trd, prl, summary = cme_capture(d)
            cap = str(d / "cme.pcap")
            for v in variants:
                check(f"cme ALL {' '.join(v) or '(defaults)'}",
                      run(a.cme, [cap, "ALL", *v], d, [CME_TRD] + [r for _, r in trd], [CME_PRL] + [r for _, r in prl], summary))
            ids = {"ESH5": "1001", "ESH5-ESM5": "2002"}
            unnamed = lambda r: r.replace(",ESH5-ESM5,", ",2002,").replace(",ESH5,", ",1001,")
            check("cme --no-def-scan (SecurityIDs as symbols)",
                  run(a.cme, [cap, "ALL", "--no-def-scan"], d, [CME_TRD] + [unnamed(r) for _, r in trd],
                      [CME_PRL] + [unnamed(r) for _, r in prl], []))
            (d / "secdef.dat").write_bytes(b"35=d\x0148=3003\x0155=ZZZ9\x01\n35=d|48=1001|55=ESH5\n")
            check("cme --secdef names an unnamed instrument",
                  run(a.cme, [cap, "ALL", "--secdef", str(d / "secdef.dat")], d, [CME_TRD] + [r for _, r in trd],
                      [CME_PRL] + [r.replace("PRL,3003,", "PRL,ZZZ9,") for _, r in prl], []))
            (d / "cme_syms.txt").write_bytes(b"ESH5-ESM5\r\n3003\n")
            check("cme symbols by name and SecurityID",
                  run(a.cme, [cap, str(d / "cme_syms.txt"), "--threads", "2"], d,
                      [CME_TRD] + [r for i, r in trd if i in (2002, 3003)], [CME_PRL] + [r for i, r in prl if i in (2002, 3003)], []))
            all_rows = ([CME_TRD] + [r for _, r in trd], [CME_PRL] + [r for _, r in prl])
            for v in [["--io", "mmap"], ["--io", "mmap", "--threads", "4", "--batch-bytes", "64"], ["--io", "read", "--threads", "3"]]:
                check(f"cme ALL {' '.join(v)}", run(a.cme, [cap, "ALL", *v], d, *all_rows, summary))
            if padded_zst(d / "cme.pcap", d / "cme.pcap.zst"):
                for v in [[], ["--threads", "4", "--batch-bytes", "4096"], ["--threads", "3", "--batch-bytes", "64", "--pool", "4"],
                          ["--io", "read"], ["--zstd-threads", "0"]]:
                    check(f"cme .zst padded {' '.join(v) or '(defaults)'}",
                          run(a.cme, [str(d / "cme.pcap.zst"), "ALL", *v], d, *all_rows, []))
                for name, fb, al, v in [("aligned 6 MB", 6 << 20, True, []),
                                        ("aligned 1 MB", 1 << 20, True, ["--threads", "4", "--batch-bytes", "4096", "--zstd-threads", "3"]),
                                        ("unaligned 700 KB", 700000, False, ["--batch-bytes", "64", "--zstd-threads", "8"])]:
                    padded_seekable(d / "cme.pcap", d / "cme_s.pcap.zst", fb, al)
                    check(f"cme seekable .zst {name} {' '.join(v) or '(defaults)'}",
                          run(a.cme, [str(d / "cme_s.pcap.zst"), "ALL", *v], d, *all_rows, []))
            else:
                print("SKIP cme .zst: no zstd command or zstandard module")
        else:
            print(f"SKIP cme: {a.cme} not built")

    print(f"\n{total - failures}/{total} passed")
    return 1 if failures or total == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
