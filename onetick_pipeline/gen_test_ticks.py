#!/usr/bin/env python3
# Emits a small packed wire_rec stream matching nasdaq_binary_loader.cpp.
# Layout (packed, little-endian): <Q B 20s d i i i i  (= 53 bytes)
#   ts_ns, rectype(0=PRL,1=TRADE), symbol[20], price, size, level, action, side
import struct, sys

FMT = "<QB20sdiiii"
assert struct.calcsize(FMT) == 53, struct.calcsize(FMT)

base_ns = 1745848800_000000000          # ~2025-04-28 14:00 UTC; value not critical
sym = b"AAPL.NASDAQ".ljust(20, b"\0")

# (ns_offset, rectype, price, size, level, action, side)
ticks = [
    (0,    0, 201.50, 300, 1, 0, 0),    # add  bid  L1
    (1000, 0, 201.55, 200, 1, 0, 1),    # add  ask  L1
    (2000, 1, 201.52, 100, 0, 0, 0),    # TRADE
    (3000, 0, 201.49, 150, 2, 1, 0),    # update bid L2
    (4000, 1, 201.53,  50, 0, 0, 0),    # TRADE
    (5000, 0, 201.55,   0, 1, 2, 1),    # delete ask L1
]

out = sys.argv[1] if len(sys.argv) > 1 else "ticks.bin"
with open(out, "wb") as f:
    for off, rt, price, size, level, action, side in ticks:
        f.write(struct.pack(FMT, base_ns + off, rt, sym, price, size, level, action, side))
print(f"wrote {len(ticks)} ticks ({len(ticks)*53} bytes) to {out}")
