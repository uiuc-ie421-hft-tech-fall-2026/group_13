"""Tests for CME/Databento symbology (piece #2).

Validated against a synthetic fixture only -- we don't have real Databento CME
definitions locally yet (Will's lane). The map's behavior (lookups, builders,
skip/last-wins rules) is what's pinned here; the real-data loader (from_dbn_*) is a
deferred seam.
"""
import csv
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))                 # tools/

from cme_symbology import SymbologyMap, from_dbn_definitions

# a tiny synthetic definitions export: 4 instruments, ESZ6 re-listed under 2 ids
FIXTURE_ROWS = [
    {"instrument_id": "42",   "raw_symbol": "ESZ6"},
    {"instrument_id": "43",   "raw_symbol": "NQZ6"},
    {"instrument_id": "7001", "raw_symbol": "ESZ6"},   # same symbol, different id
    {"instrument_id": "88",   "raw_symbol": "CLF7"},
]


# ---- lookups ----------------------------------------------------------------
def test_symbol_lookup_and_membership():
    sm = SymbologyMap.from_rows(FIXTURE_ROWS)
    assert sm.symbol(42) == "ESZ6"
    assert sm.symbol("43") == "NQZ6"          # string id accepted
    assert sm.symbol(999) is None             # unknown id
    assert 42 in sm and 999 not in sm
    assert len(sm) == 4


def test_symbols_and_ids_sets():
    sm = SymbologyMap.from_rows(FIXTURE_ROWS)
    assert sm.symbols() == {"ESZ6", "NQZ6", "CLF7"}
    assert sm.instrument_ids() == {42, 43, 7001, 88}
    assert sm.ids_for("ESZ6") == {42, 7001}   # a symbol can have several ids
    assert sm.ids_for("ZZZ") == set()


# ---- builder rules ----------------------------------------------------------
def test_rows_missing_fields_or_blank_are_skipped():
    rows = FIXTURE_ROWS + [
        {"instrument_id": "", "raw_symbol": "BLANKID"},
        {"instrument_id": "9", "raw_symbol": ""},
        {"instrument_id": "10"},                        # no symbol field
        {"raw_symbol": "NOID"},                         # no id field
    ]
    sm = SymbologyMap.from_rows(rows)
    assert len(sm) == 4                                 # only the 4 good rows
    assert "BLANKID" not in sm.symbols()


def test_duplicate_id_last_wins():
    sm = SymbologyMap.from_rows([
        {"instrument_id": "5", "raw_symbol": "OLD"},
        {"instrument_id": "5", "raw_symbol": "NEW"},
    ])
    assert sm.symbol(5) == "NEW"


def test_custom_field_names():
    sm = SymbologyMap.from_rows(
        [{"id": "1", "sym": "AAA"}], id_field="id", sym_field="sym")
    assert sm.symbol(1) == "AAA"


# ---- CSV / JSON exports -----------------------------------------------------
def test_from_csv_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "defs.csv")
        with open(p, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["instrument_id", "raw_symbol"])
            w.writeheader()
            w.writerows(FIXTURE_ROWS)
        sm = SymbologyMap.from_csv(p)
    assert sm.symbol(7001) == "ESZ6" and len(sm) == 4


def test_from_json_array_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "defs.json")
        with open(p, "w") as f:
            json.dump(FIXTURE_ROWS, f)
        sm = SymbologyMap.from_json(p)
    assert sm.symbol(88) == "CLF7" and len(sm) == 4


def test_from_json_jsonl_the_databento_shape():
    # Databento's real export is JSON Lines (one record object per line), not an array
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "defs.jsonl")
        with open(p, "w") as f:
            for r in FIXTURE_ROWS:
                f.write(json.dumps(r) + "\n")
        sm = SymbologyMap.from_json(p)
    assert sm.symbol(42) == "ESZ6" and sm.symbol(88) == "CLF7" and len(sm) == 4


def test_from_json_single_object():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "one.json")
        with open(p, "w") as f:
            json.dump({"instrument_id": "9", "raw_symbol": "SOLO"}, f)
        sm = SymbologyMap.from_json(p)
    assert sm.symbol(9) == "SOLO" and len(sm) == 1


# ---- robustness: one bad row can't kill the whole map -----------------------
def test_garbage_instrument_id_is_skipped_not_fatal():
    rows = FIXTURE_ROWS + [{"instrument_id": "N/A", "raw_symbol": "BADID"},
                           {"instrument_id": "garbage", "raw_symbol": "ALSO"}]
    sm = SymbologyMap.from_rows(rows)             # must not raise
    assert len(sm) == 4 and "BADID" not in sm.symbols()


def test_non_mapping_rows_are_skipped():
    rows = ["not-a-record", 5, None, {"instrument_id": "1", "raw_symbol": "AAA"}]
    sm = SymbologyMap.from_rows(rows)             # must not raise on a bare string
    assert len(sm) == 1 and sm.symbol(1) == "AAA"


# ---- deferred raw-DBN seam --------------------------------------------------
def test_dbn_loader_is_a_clear_deferred_seam():
    try:
        from_dbn_definitions("whatever.dbn")
        assert False, "expected NotImplementedError"
    except NotImplementedError as e:
        assert "deferred" in str(e).lower()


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
