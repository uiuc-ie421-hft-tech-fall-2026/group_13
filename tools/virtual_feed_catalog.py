"""Virtual feed FS, piece #3: the catalog of virtual files.

Given a directory of parsed data, this enumerates the virtual files the filesystem
exposes -- one per parsed (symbol/window) day -- and serves each as an on-demand
``VirtualTextTickFile`` (piece #1). It is the ``readdir`` / ``getattr`` layer: it
answers "what files are in here?" and "how big is this one?" without ever writing a
byte to disk.

IEX pairs are discovered as ``<stem>_trd.csv`` + ``<stem>_prl.csv`` and exposed as
``<stem>.txt``. (The CME/Databento path adds symbology, piece #2, to split a
multi-symbol capture into per-symbol virtual files; this IEX catalog needs none --
each parsed pair is already one symbol/window.)
"""
from __future__ import annotations

import csv
import os
from typing import Mapping

from virtual_feed_fs import VirtualTextTickFile, iex_virtual_file

_TRD = "_trd.csv"
_PRL = "_prl.csv"


class VirtualFeedCatalog:
    """A read-only catalog of virtual text-tick files, keyed by file name.

    `entries` maps a virtual file name (e.g. "20261103.txt") to its backing
    (trd_csv, prl_csv) pair. VirtualTextTickFile objects are created lazily and
    cached, so sizes/reads don't re-scan the catalog.
    """

    def __init__(self, entries: Mapping[str, tuple[str, str]]):
        self._entries: dict[str, tuple[str, str]] = dict(entries)
        self._files: dict[str, VirtualTextTickFile] = {}
        self._symbols: dict[str, str | None] = {}

    @classmethod
    def scan(cls, directory: str) -> "VirtualFeedCatalog":
        """Discover <stem>_trd.csv + <stem>_prl.csv pairs in `directory` -> entries.
        A trd with no matching prl (or vice versa) is skipped, not half-exposed."""
        names = set(os.listdir(directory))
        entries: dict[str, tuple[str, str]] = {}
        for fn in sorted(names):
            if not fn.endswith(_TRD):
                continue
            stem = fn[: -len(_TRD)]
            prl = stem + _PRL
            if prl in names:
                entries[stem + ".txt"] = (os.path.join(directory, fn),
                                          os.path.join(directory, prl))
        return cls(entries)

    # ---- directory listing / stats ----
    def names(self) -> list[str]:
        """Sorted virtual file names -- the readdir() answer."""
        return sorted(self._entries)

    def has(self, name: str) -> bool:
        return name in self._entries

    def _file(self, name: str) -> VirtualTextTickFile:
        if name not in self._entries:
            raise KeyError(name)
        vf = self._files.get(name)
        if vf is None:
            trd, prl = self._entries[name]
            vf = iex_virtual_file(trd, prl)
            self._files[name] = vf
        return vf

    def size(self, name: str) -> int:
        """Byte length of a virtual file -- the getattr() st_size answer."""
        return self._file(name).size

    def open(self, name: str) -> VirtualTextTickFile:
        return self._file(name)

    def read(self, name: str, offset: int, size: int) -> bytes:
        return self._file(name).read(offset, size)

    def symbol(self, name: str) -> str | None:
        """The instrument symbol in a virtual file (first data row's Symbol column),
        memoized so repeated listings don't re-parse the CSV."""
        if name not in self._symbols:
            trd, _prl = self._entries[name]
            sym = None
            with open(trd, newline="") as f:
                for r in csv.DictReader(f):
                    sym = r.get("Symbol")
                    break
            self._symbols[name] = sym
        return self._symbols[name]


if __name__ == "__main__":
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    d = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        here, "..", "server", "dataloaders", "example_data", "iex_20261103")
    cat = VirtualFeedCatalog.scan(d)
    print(f"virtual feed catalog over {d}:")
    for name in cat.names():
        print(f"  {name:28s} {cat.size(name):>10,} bytes   symbol={cat.symbol(name)}")
