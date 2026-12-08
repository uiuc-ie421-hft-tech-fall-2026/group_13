"""Tests for the virtual feed filesystem (piece #1).

The central test is the lossless-equivalence proof: the bytes a VirtualTextTickFile
serves on demand must be byte-for-byte identical to the physical text-tick file the
existing converter writes. The rest pin down random-access read() semantics -- the
part a FUSE read(path, size, offset) handler relies on.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))                 # tools/

from virtual_feed_fs import VirtualTextTickFile, iex_virtual_file
from csv_to_text_tick import convert

SAMPLE = os.path.join(HERE, "..", "..", "server", "dataloaders", "example_data", "iex_20261103")
TRD = os.path.join(SAMPLE, "aapl_1000_1005_trd.csv")
PRL = os.path.join(SAMPLE, "aapl_1000_1005_prl.csv")


# ---- the proof: virtual bytes == physical file bytes ------------------------
def test_virtual_matches_physical_file_byte_for_byte():
    vf = iex_virtual_file(TRD, PRL)
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "feed.txt")
        convert(TRD, PRL, out)                     # the physical file SS would read
        with open(out, "rb") as f:
            physical = f.read()
    assert vf.readall() == physical
    assert vf.size == len(physical)


# ---- random access: read(offset, size) == readall()[offset:offset+size] -----
def _hand_file():
    lines = ["alpha", "bravo", "charlie", "delta", "echo"]   # 5 lines
    return VirtualTextTickFile(lambda: iter(lines)), lines


def test_read_equals_slice_across_many_ranges():
    vf, _ = _hand_file()
    whole = vf.readall()
    n = len(whole)
    # every offset, a spread of sizes -- crosses line boundaries and mid-line cuts
    for off in range(0, n + 2):
        for size in (0, 1, 3, 6, 7, n):
            assert vf.read(off, size) == whole[off:off + size], (off, size)


def test_read_sequential_reassembles_whole_file():
    vf = iex_virtual_file(TRD, PRL)
    whole = vf.readall()
    chunks, pos, step = [], 0, 4096
    while pos < vf.size:
        b = vf.read(pos, step)
        assert b                                   # must make progress
        chunks.append(b)
        pos += len(b)
    assert b"".join(chunks) == whole               # SS reading front-to-back


def test_read_past_eof_and_nonpositive():
    vf, _ = _hand_file()
    n = vf.size
    assert vf.read(n, 10) == b""                    # at EOF
    assert vf.read(n + 5, 10) == b""                # past EOF
    assert vf.read(0, 0) == b""                     # zero size
    assert vf.read(-1, 10) == b""                   # negative offset
    assert vf.read(n - 1, 10) == vf.readall()[n - 1:]  # short tail at EOF


def test_read_single_bytes_rebuilds_file():
    vf, _ = _hand_file()
    whole = vf.readall()
    assert bytes(vf.read(i, 1)[0] for i in range(len(whole))) == whole


# ---- laziness ---------------------------------------------------------------
def test_not_materialized_until_used():
    vf = iex_virtual_file(TRD, PRL)
    assert vf._lines is None                        # nothing generated yet
    _ = vf.read(0, 10)                              # a read materializes the lines
    assert vf._lines is not None


def test_size_streams_without_materializing_lines():
    # size()/byte_len() must NOT build the line cache -- so stat/ls over many files
    # doesn't resident-set every file's decoded bytes at once.
    vf = iex_virtual_file(TRD, PRL)
    assert vf._lines is None and vf._size is None
    n = vf.size
    assert n > 0 and vf._size == n
    assert vf._lines is None                         # size cached only the integer
    vf.read(0, 10)                                   # a real read does materialize
    assert vf._lines is not None
    assert vf.size == n                              # consistent before/after


def test_factory_called_fresh_each_materialize():
    # a factory returning a one-shot iterator must still work (we call it once,
    # then cache) -- guards against accidentally exhausting a generator twice.
    calls = {"n": 0}

    def factory():
        calls["n"] += 1
        return iter(["one", "two", "three"])

    vf = VirtualTextTickFile(factory)
    a = vf.readall()
    b = vf.read(0, vf.size)                          # second use hits the cache
    assert a == b == b"one\ntwo\nthree\n"
    assert calls["n"] == 1                           # materialized exactly once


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
