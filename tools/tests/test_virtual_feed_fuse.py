"""Tests for the FUSE adapter's pure handler logic (piece #4).

These exercise VirtualFeedFS directly -- no mount, no fusepy -- which is the whole
point of splitting the handler logic out from the mount. The actual mount is a VM
step; here we prove getattr/readdir/read behave correctly and mount() fails loudly
when fusepy is absent.
"""
import os
import stat
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))                 # tools/

from virtual_feed_catalog import VirtualFeedCatalog
from virtual_feed_fuse import VirtualFeedFS, mount

SAMPLE = os.path.join(HERE, "..", "..", "server", "dataloaders", "example_data", "iex_20261103")


def _fs():
    return VirtualFeedFS(VirtualFeedCatalog.scan(SAMPLE))


def test_getattr_root_is_a_dir():
    st = _fs().getattr("/")
    assert stat.S_ISDIR(st["st_mode"])
    assert st["st_mode"] & 0o777 == 0o555          # read+exec, no write


def test_getattr_file_reports_size():
    fs = _fs()
    st = fs.getattr("/aapl_1000_1005.txt")
    assert stat.S_ISREG(st["st_mode"])
    assert st["st_mode"] & 0o777 == 0o444          # read-only
    assert st["st_size"] == fs.catalog.size("aapl_1000_1005.txt")


def test_getattr_missing_raises():
    try:
        _fs().getattr("/nope.txt")
        assert False, "expected FileNotFoundError"
    except FileNotFoundError:
        pass


def test_readdir_lists_catalog():
    fs = _fs()
    entries = fs.readdir("/")
    assert "." in entries and ".." in entries
    for name in fs.catalog.names():
        assert name in entries


def test_readdir_non_root_raises():
    try:
        _fs().readdir("/sub")
        assert False, "expected FileNotFoundError"
    except FileNotFoundError:
        pass


def test_read_matches_catalog_bytes():
    fs = _fs()
    name = "aapl_1000_1005.txt"
    size = fs.catalog.size(name)
    assert fs.read("/" + name, size, 0) == fs.catalog.read(name, 0, size)   # whole file
    assert fs.read("/" + name, 300, 5000) == fs.catalog.read(name, 5000, 300)  # a seek
    # reassemble via sequential reads, like SS reading front-to-back
    chunks, pos = [], 0
    while pos < size:
        b = fs.read("/" + name, 4096, pos)
        assert b
        chunks.append(b); pos += len(b)
    assert b"".join(chunks) == fs.catalog.open(name).readall()


def test_read_missing_raises():
    try:
        _fs().read("/nope.txt", 10, 0)
        assert False, "expected FileNotFoundError"
    except FileNotFoundError:
        pass


def test_mount_without_fusepy_fails_clearly():
    # fusepy isn't installed in this env; mount() must raise a clear, actionable
    # error rather than a bare ImportError.
    try:
        mount(VirtualFeedCatalog.scan(SAMPLE), "/tmp/does_not_matter")
        assert False, "expected RuntimeError (fusepy absent)"
    except RuntimeError as e:
        assert "fusepy" in str(e).lower()
    except ImportError:
        assert False, "mount() should wrap the missing-fusepy case in RuntimeError"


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
