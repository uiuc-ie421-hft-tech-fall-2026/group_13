"""Tests for the virtual feed catalog (piece #3)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))                 # tools/

from virtual_feed_catalog import VirtualFeedCatalog
from virtual_feed_fs import iex_virtual_file

SAMPLE = os.path.join(HERE, "..", "..", "server", "dataloaders", "example_data", "iex_20261103")
TRD = os.path.join(SAMPLE, "aapl_1000_1005_trd.csv")
PRL = os.path.join(SAMPLE, "aapl_1000_1005_prl.csv")


def test_scan_discovers_paired_files_only():
    cat = VirtualFeedCatalog.scan(SAMPLE)
    names = cat.names()
    assert "aapl_1000_1005.txt" in names
    assert "slice10k_all.txt" in names
    # a *_trd without a matching *_prl (or vice versa) must not appear; both sample
    # stems are complete pairs, so every name must end in .txt and resolve
    assert all(n.endswith(".txt") and cat.has(n) for n in names)


def test_size_and_read_match_the_virtual_file():
    cat = VirtualFeedCatalog.scan(SAMPLE)
    ref = iex_virtual_file(TRD, PRL)
    assert cat.size("aapl_1000_1005.txt") == ref.size
    assert cat.read("aapl_1000_1005.txt", 0, ref.size) == ref.readall()
    assert cat.read("aapl_1000_1005.txt", 1000, 250) == ref.read(1000, 250)


def test_symbol_from_data():
    cat = VirtualFeedCatalog.scan(SAMPLE)
    assert cat.symbol("aapl_1000_1005.txt") == "AAPL"
    assert cat.symbol("slice10k_all.txt") == "WDAY"


def test_missing_name_raises():
    cat = VirtualFeedCatalog.scan(SAMPLE)
    assert not cat.has("nope.txt")
    for call in (lambda: cat.size("nope.txt"),
                 lambda: cat.read("nope.txt", 0, 10),
                 lambda: cat.open("nope.txt")):
        try:
            call(); assert False, "expected KeyError"
        except KeyError:
            pass


def test_explicit_entries_and_caching():
    cat = VirtualFeedCatalog({"x.txt": (TRD, PRL)})
    assert cat.names() == ["x.txt"]
    assert cat.open("x.txt") is cat.open("x.txt")      # cached, not rebuilt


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
