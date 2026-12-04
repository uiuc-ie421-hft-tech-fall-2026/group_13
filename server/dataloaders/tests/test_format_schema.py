"""Guards the OneTick ASCII-loader format file against CSV-schema drift.

We can't run the real loader without a OneTick license, but we CAN prove the
format map (`server/dataloaders/generic`) reads the right CSV column for every
OneTick field. This is exactly the bug that was lurking: when the Message ID
column was added, every PRL data column shifted by one and the PRL block went
stale. This test reads the current parser output headers and asserts each
`get N` lands on the column it's supposed to.
"""
import os
import re
import csv
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DL = os.path.dirname(HERE)                      # server/dataloaders
GENERIC = os.path.join(DL, "generic")
SAMPLE = os.path.join(DL, "example_data", "iex_20261103")
TRD_CSV = os.path.join(SAMPLE, "aapl_1000_1005_trd.csv")
PRL_CSV = os.path.join(SAMPLE, "aapl_1000_1005_prl.csv")

# What each OneTick field is *supposed* to read, by CSV column header name.
EXPECTED = {
    "T": {
        "COLLECTION_TIME": "Packet Capture Time",
        "SEND_TIME": "Send Time",
        "MESSAGE_ID": "Message ID",
        "PRICE": "Price",
        "SIZE": "Size",
        "TRADE_ID": "Trade ID",
    },
    "PRL": {
        "COLLECTION_TIME": "Packet Capture Time",
        "SEND_TIME": "Send Time",
        "MESSAGE_ID": "Message ID",
        "PRICE": "Price",
        "SIZE": "Size",
        "RECORD_TYPE": "Record Type",
        "EVENT_FLAG": "Flag",
        "BUY_SELL_FLAG": "ASK",
    },
}
TICKTYPE_COL = "Tick Type"   # the value_eq discriminator column


def parse_generic(path):
    """-> {type_name: {"disc": col_index, "fields": {field: get_index|None}}}."""
    blocks, cur = {}, None
    with open(path) as f:
        for raw in f:
            line = raw.strip()
            if line.startswith("#") or not line:
                continue
            m = re.match(r"type\s+(\S+)\s*=\s*\(\s*value_eq\s+(\d+)\s+(\S+)\s*\)", line)
            if m:
                cur = m.group(1)
                blocks[cur] = {"disc": int(m.group(2)), "disc_val": m.group(3), "fields": {}}
                continue
            m = re.match(r"field\s+(\S+)\s+\S+.*=\s*\((.*)\)\s*$", line)
            if m and cur:
                name, expr = m.group(1), m.group(2)
                g = re.search(r"get\s+(\d+)", expr)   # first column reference, if any
                blocks[cur]["fields"][name] = int(g.group(1)) if g else None
    return blocks


def header(path):
    with open(path, newline="") as f:
        return next(csv.reader(f))


def check_type(tname, block, hdr):
    errs = []
    # discriminator must test the Tick Type column
    if hdr[block["disc"]] != TICKTYPE_COL:
        errs.append(f"{tname}: value_eq points at col {block['disc']} "
                    f"({hdr[block['disc']]!r}), expected the {TICKTYPE_COL!r} column")
    for field, want_col in EXPECTED[tname].items():
        if field not in block["fields"]:
            errs.append(f"{tname}: missing field {field}"); continue
        idx = block["fields"][field]
        if idx is None:
            errs.append(f"{tname}.{field}: no column reference"); continue
        if idx >= len(hdr):
            errs.append(f"{tname}.{field}: get {idx} out of range"); continue
        if hdr[idx] != want_col:
            errs.append(f"{tname}.{field}: get {idx} -> {hdr[idx]!r}, expected {want_col!r}")
    return errs


def test_format_matches_current_csv_schema():
    blocks = parse_generic(GENERIC)
    assert "T" in blocks and "PRL" in blocks, "generic must define both T and PRL types"
    errs = check_type("T", blocks["T"], header(TRD_CSV))
    errs += check_type("PRL", blocks["PRL"], header(PRL_CSV))
    assert not errs, "format/schema mismatch:\n  " + "\n  ".join(errs)


def test_prl_price_and_size_not_swapped():
    """The exact drift that was present: PRL PRICE/SIZE off by one."""
    blocks = parse_generic(GENERIC)
    hdr = header(PRL_CSV)
    assert hdr[blocks["PRL"]["fields"]["PRICE"]] == "Price"
    assert hdr[blocks["PRL"]["fields"]["SIZE"]] == "Size"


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
