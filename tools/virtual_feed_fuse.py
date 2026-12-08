"""Virtual feed FS, piece #4: the FUSE adapter.

The actual mount is the only part that needs a real Linux + FUSE environment
(`fusepy` + libfuse), so this is split in two:

* ``VirtualFeedFS`` -- the pure handler logic (getattr / readdir / read) backed by a
  VirtualFeedCatalog. No `fuse` import, so it is fully unit-testable *without*
  mounting anything. This is where the real behavior lives.
* ``mount()`` -- a thin adapter that lazily imports `fusepy`, wraps VirtualFeedFS in
  a ``fuse.Operations``, and mounts it read-only. Run it on the Linux VM (or WSL2 on
  the Windows rig): ``python3 virtual_feed_fuse.py <data_dir> <mountpoint>``.

So Strategy Studio can `open()`/`read()` files under the mountpoint and the bytes
are produced on demand from the parsed data -- nothing is ever decoded to disk.
"""
from __future__ import annotations

import os
import stat
import time

from virtual_feed_catalog import VirtualFeedCatalog


class VirtualFeedFS:
    """Pure filesystem handlers over a VirtualFeedCatalog (no FUSE dependency).

    A flat, read-only tree: the root directory lists one virtual file per catalog
    entry, each served on demand. Missing paths raise FileNotFoundError, which the
    FUSE adapter maps to ENOENT.
    """

    def __init__(self, catalog: VirtualFeedCatalog):
        self.catalog = catalog
        self._t = int(time.time())

    def _stat(self, mode: int, size: int) -> dict:
        return {"st_mode": mode, "st_nlink": 1 if stat.S_ISREG(mode) else 2,
                "st_size": size, "st_ctime": self._t, "st_mtime": self._t,
                "st_atime": self._t, "st_uid": os.getuid(), "st_gid": os.getgid()}

    def getattr(self, path: str) -> dict:
        if path == "/":
            return self._stat(stat.S_IFDIR | 0o555, 0)
        name = path.lstrip("/")
        if self.catalog.has(name):
            return self._stat(stat.S_IFREG | 0o444, self.catalog.size(name))
        raise FileNotFoundError(path)

    def readdir(self, path: str) -> list[str]:
        if path != "/":
            raise FileNotFoundError(path)
        return [".", ".."] + self.catalog.names()

    def read(self, path: str, size: int, offset: int) -> bytes:
        name = path.lstrip("/")
        if not self.catalog.has(name):
            raise FileNotFoundError(path)
        return self.catalog.read(name, offset, size)


def mount(catalog: VirtualFeedCatalog, mountpoint: str, foreground: bool = True) -> None:
    """Mount the virtual feed FS read-only at `mountpoint`. Needs fusepy + libfuse
    (Linux / WSL2); raises a clear error elsewhere."""
    try:
        from fuse import FUSE, FuseOSError, Operations
    except ImportError as e:  # pragma: no cover - environment-dependent
        raise RuntimeError(
            "fusepy not installed. On the Linux VM (or WSL2 on the Windows rig): "
            "`pip install fusepy` and ensure libfuse is present, then re-run.") from e
    import errno

    vfs = VirtualFeedFS(catalog)

    class _Ops(Operations):                       # pragma: no cover - needs a mount
        def getattr(self, path, fh=None):
            try:
                return vfs.getattr(path)
            except FileNotFoundError:
                raise FuseOSError(errno.ENOENT)

        def readdir(self, path, fh):
            try:
                return vfs.readdir(path)
            except FileNotFoundError:
                raise FuseOSError(errno.ENOENT)

        def open(self, path, flags):
            if flags & (os.O_WRONLY | os.O_RDWR):
                raise FuseOSError(errno.EROFS)     # read-only filesystem
            if not vfs.catalog.has(path.lstrip("/")):
                raise FuseOSError(errno.ENOENT)
            return 0

        def read(self, path, size, offset, fh):
            try:
                return vfs.read(path, size, offset)
            except FileNotFoundError:
                raise FuseOSError(errno.ENOENT)

    FUSE(_Ops(), mountpoint, foreground=foreground, ro=True, nothreads=True)


if __name__ == "__main__":  # pragma: no cover
    import sys
    if len(sys.argv) != 3:
        sys.exit("usage: python3 virtual_feed_fuse.py <data_dir> <mountpoint>")
    data_dir, mountpoint = sys.argv[1], sys.argv[2]
    cat = VirtualFeedCatalog.scan(data_dir)
    print(f"mounting {len(cat.names())} virtual files from {data_dir} at {mountpoint} "
          f"(read-only, Ctrl-C to unmount)")
    mount(cat, mountpoint)
