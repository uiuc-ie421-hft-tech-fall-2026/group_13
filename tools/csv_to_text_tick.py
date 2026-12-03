"""Convert our parsed IEX CSVs into Strategy Studio text-tick format.

This is the bridge that lets our own pipeline feed Strategy Studio (via a file
or a named FIFO) without the OneTick->SS adapter. The output format matches the
FIN556 group_01 parser, whose output already reconciles 1:1 with ours on the
Nov 3 data, and which is known to load in Strategy Studio's TextTickReader
(DepthUpdateByPrice):

  Trade:  COLLECTION_TIME,SOURCE_TIME,SEQ_NUM,T,IEX,PRICE,SIZE
  Book:   COLLECTION_TIME,SOURCE_TIME,SEQ_NUM,P,IEX,SIDE,PRICE,SIZE,,,,IS_PARTIAL
          SIDE: 1=bid, 2=ask.  IS_PARTIAL: 1 when IEX event flag=0 (more pieces
          coming), 0 when flag=1 (complete).

Trades and book updates are merged into one stream ordered by Message ID (the
IEX feed's global sequence number).

Usage:
    python3 tools/csv_to_text_tick.py TRD_CSV PRL_CSV OUT[.txt|.txt.gz]
"""
from __future__ import annotations
import sys, csv, gzip
from datetime import datetime, timezone


def ns_to_str(ns: int) -> str:
    """Epoch nanoseconds -> 'YYYY-MM-DD HH:MM:SS.fffffffff' in UTC."""
    sec, frac = divmod(int(ns), 1_000_000_000)
    base = datetime.fromtimestamp(sec, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return f"{base}.{frac:09d}"


def iter_trades(path):
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            seq = int(r["Message ID"])
            line = "%s,%s,%d,T,IEX,%.6f,%d" % (
                ns_to_str(r["Packet Capture Time"]), ns_to_str(r["Send Time"]),
                seq, float(r["Price"]), int(r["Size"]))
            yield seq, line


def iter_prl(path):
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            seq = int(r["Message ID"])
            side = 2 if int(r["ASK"]) == 1 else 1          # 1=bid, 2=ask
            is_partial = 1 if int(r["Flag"]) == 0 else 0   # flag 0 = partial
            line = "%s,%s,%d,P,IEX,%d,%.6f,%d,,,,%d" % (
                ns_to_str(r["Packet Capture Time"]), ns_to_str(r["Send Time"]),
                seq, side, float(r["Price"]), int(r["Size"]), is_partial)
            yield seq, line


def convert(trd_csv, prl_csv, out_path):
    rows = list(iter_trades(trd_csv)) + list(iter_prl(prl_csv))
    rows.sort(key=lambda x: x[0])                          # by Message ID (feed order)
    opener = gzip.open if out_path.endswith(".gz") else open
    n_t = n_p = 0
    with opener(out_path, "wt") as out:
        for _seq, line in rows:
            out.write(line + "\n")
            if ",T,IEX," in line:
                n_t += 1
            else:
                n_p += 1
    return n_t, n_p


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    trd, prl, out = sys.argv[1], sys.argv[2], sys.argv[3]
    n_t, n_p = convert(trd, prl, out)
    print(f"wrote {out}: {n_t} trade (T) ticks, {n_p} book (P) ticks, "
          f"{n_t + n_p} total")
