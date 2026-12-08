"""Virtual feed filesystem -- piece #1: a Strategy Studio text-tick file that
exists only virtually.

Its bytes are generated on demand from our parsed data and NEVER written to disk,
and it supports random-access ``read(offset, size)`` -- exactly what a FUSE
``read(path, size, offset)`` handler needs. This is the testable core of the
virtual-FS stretch goal (see docs/VIRTUAL_FEED_FS_PLAN.md); the FUSE mount is a thin
wrapper added later, on the Linux VM.

It reuses the existing producer unchanged: ``tools/ss_feed.feed_lines`` already
yields the ordered SS text-tick lines, and ``csv_to_text_tick.convert`` writes the
*physical* version of the same bytes. So the correctness proof is simply:

    VirtualTextTickFile(iex factory).readall() == bytes of convert()'s file

-- byte-for-byte, the same lossless-equivalence idea used throughout this project.

Random access is served via a line-offset index (cumulative byte offset per line),
so a read of any ``[offset, offset+size)`` range assembles only the lines it needs,
whether SS reads sequentially or seeks around.

Scope note (piece #1): ``size``/``byte_len`` streams and retains only an integer, so
a stat/``ls`` over many virtual files stays cheap. ``read()``, however, materializes
that one file's text-tick lines once and caches them (the offset index is over the
in-memory lines). That is fine for a day's data and proves the random-access
``read()`` interface a FUSE handler needs. Making read() itself truly lazy -- an
index over the *backing source* (CSV, later the pcap) so a 1-byte read never decodes
the whole day -- is a later piece (see docs/VIRTUAL_FEED_FS_PLAN.md).
"""
from __future__ import annotations

import bisect
import os
import sys
from typing import Callable, Iterable

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ss_feed import feed_lines  # noqa: E402


class VirtualTextTickFile:
    """A read-only file whose bytes are produced on demand from a line source.

    `line_factory()` must return a fresh iterable of text-tick lines (without the
    trailing newline), in feed order. Nothing is materialized until the first size
    or read call; after that the lines + offset index are cached for O(log n) reads.
    """

    def __init__(self, line_factory: Callable[[], Iterable[str]]):
        self._factory = line_factory
        self._lines: list[bytes] | None = None     # each line incl. its "\n"
        self._offsets: list[int] | None = None      # cumulative start byte of each line
        self._size: int | None = None

    def _materialize(self) -> None:
        if self._lines is not None:
            return
        lines: list[bytes] = []
        offsets: list[int] = []
        pos = 0
        for ln in self._factory():
            b = (ln + "\n").encode()
            offsets.append(pos)
            pos += len(b)
            lines.append(b)
        self._lines, self._offsets, self._size = lines, offsets, pos

    def byte_len(self) -> int:
        """Total byte length WITHOUT retaining the decoded file: streams the lines and
        sums their byte lengths, caching only the integer. A full read() still
        materializes and caches the lines, but a stat/getattr needs only this -- so an
        `ls -l` over many virtual files can't resident-set every file's bytes at once.
        """
        if self._size is not None:
            return self._size
        total = 0
        for ln in self._factory():
            total += len((ln + "\n").encode())
        self._size = total
        return total

    @property
    def size(self) -> int:
        """Total byte length of the virtual file (what FUSE getattr reports).

        Served by byte_len(), which streams rather than materializing, so stat/ls
        over the whole mount stays cheap on memory.
        """
        return self.byte_len()

    def read(self, offset: int, size: int) -> bytes:
        """Return bytes [offset, offset+size) of the virtual file.

        Out-of-range or non-positive reads return b"" / a short tail, matching normal
        file read() semantics at EOF.
        """
        self._materialize()
        assert self._lines is not None and self._offsets is not None and self._size is not None
        if size <= 0 or offset < 0 or offset >= self._size:
            return b""
        end = min(offset + size, self._size)
        # offsets is sorted, so bracket the range with two binary searches: i is the
        # first line containing `offset`, k is one past the last line that starts
        # before `end`. Join just those lines, then trim the partial first/last line.
        i = bisect.bisect_right(self._offsets, offset) - 1
        k = bisect.bisect_left(self._offsets, end)
        chunk = b"".join(self._lines[i:k])
        start_cut = offset - self._offsets[i]
        return chunk[start_cut:start_cut + (end - offset)]

    def readall(self) -> bytes:
        """The whole virtual file -- used by the lossless-equivalence proof."""
        self._materialize()
        assert self._lines is not None
        return b"".join(self._lines)


def iex_virtual_file(trd_csv: str, prl_csv: str) -> VirtualTextTickFile:
    """A virtual SS text-tick file for one parsed IEX day (symbol is on each tick,
    so no symbology step is needed -- that's the CME/Databento path, piece #2).

    Byte-identity with the physical file holds because this reuses feed_lines(),
    the SAME ordered producer csv_to_text_tick.convert() writes from (both do
    list(iter_trades)+list(iter_prl) then a stable sort by Message ID, so equal-seq
    trade-before-book ties match). The test asserts it against the real convert();
    if convert()'s ordering ever changes, that test is what catches the drift.
    """
    return VirtualTextTickFile(lambda: feed_lines(trd_csv, prl_csv))


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    sample = os.path.join(here, "..", "server", "dataloaders", "example_data", "iex_20261103")
    trd = sys.argv[1] if len(sys.argv) > 1 else os.path.join(sample, "aapl_1000_1005_trd.csv")
    prl = sys.argv[2] if len(sys.argv) > 2 else os.path.join(sample, "aapl_1000_1005_prl.csv")
    vf = iex_virtual_file(trd, prl)
    print(f"virtual file AAPL: {vf.size:,} bytes, generated on demand (never on disk)")
    head = vf.read(0, 200).decode(errors="replace").splitlines()
    print("first lines, served from a read(0, 200):")
    for ln in head[:3]:
        print("  " + ln)
    # demonstrate a seek: read a 120-byte window from the middle
    mid = vf.read(vf.size // 2, 120).decode(errors="replace").splitlines()
    print(f"a 120-byte read() from the middle (offset {vf.size // 2:,}):")
    for ln in mid[1:3]:
        print("  " + ln)
