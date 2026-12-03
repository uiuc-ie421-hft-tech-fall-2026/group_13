"""Tests for the CSV -> Strategy Studio text-tick converter."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from csv_to_text_tick import ns_to_str


def test_ns_to_str_matches_group01_example():
    # group_01's parser emitted this exact string for send_time 1793710825443008719
    assert ns_to_str(1793710825443008719) == "2026-11-03 13:00:25.443008719"


def test_ns_to_str_pads_nanoseconds():
    # fractional part must be 9 digits, zero-padded
    assert ns_to_str(1_000_000_000) == "1970-01-01 00:00:01.000000000"
    assert ns_to_str(1_000_000_007) == "1970-01-01 00:00:01.000000007"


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
