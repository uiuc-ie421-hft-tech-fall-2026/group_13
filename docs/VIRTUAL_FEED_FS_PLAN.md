# Virtual feed filesystem — design / stretch-goal plan

**Status:** stretch goal (bonus). Strategy Studio is out of the required scope, so
this is a "headline feature," not a graded deliverable. Suggested by the instructor
(Dec 7 2026). Build it *after* the required deliverables are solid.

## The idea

Today: `pcap → parser → write a physical .txt/.csv to disk → Strategy Studio reads it`.
That keeps two copies of the data (pcap + decoded file) and forces decoding the whole
day up front even if SS reads only part of it.

Instead: a **FUSE filesystem** that presents *virtual* files (e.g.
`AAPL_20261103.txt`) that do not exist on disk. When SS opens one and reads, the
`read(path, size, offset)` handler decodes just that slice of the pcap on the fly and
returns the bytes. The decoded file is never written; we only decode what's read.

## Background the instructor flagged

- **FUSE / libfuse** = "Filesystem in Userspace": implement a filesystem as an
  ordinary program by providing handlers — `readdir` (list a dir), `getattr` (file
  stats/size), `read(path, size, offset)` (return a byte range). `fusepy` is the
  Python binding. The OS routes SS's file ops to our handlers.
- **Symbology metadata (CME / Databento).** A CME tick carries a numeric
  `instrument_id`, **not** the symbol, and the `instrument_id → symbol` map lives in
  separate daily *definition records*. To expose one virtual file per symbol we must
  build that map first (the "bit of metadata" the instructor mentioned). **IEX is
  easier** — the symbol is on each tick, so no symbology step there.

## How it sits on the existing work

- **OneTick-lite** (`server/dataloaders/onetick_lite.py`) is the *storage/query* side.
  This is the *feed/ingest* side — a different station that composes with it.
- **The producer already exists.** `tools/ss_feed.py` (`feed_lines`) and
  `tools/csv_to_text_tick.py` (`convert`) already turn parsed CSVs into ordered SS
  text-tick bytes and stream them through a FIFO (`tools/ss_feed_demo.py`). The
  virtual FS **reuses that exact text-tick generation**; instead of piping to a FIFO
  it serves the bytes as virtual files on demand. That's the "half already done."

## Build order (hard, testable core first; FUSE last, on the VM)

1. ✅ **Lazy text-tick file for IEX** (`tools/virtual_feed_fs.py`) — `read(offset,
   size)` over the generated text-tick bytes via a line-offset index. Byte-identical
   to the physical file. 7/7 tests.
2. ✅ **Symbology map** (`tools/cme_symbology.py`) — `instrument_id → symbol` from a
   Databento definitions export (CSV/JSON); raw-DBN loader is a deferred seam pending
   real CME data (Will's lane). Self-contained, 8/8 tests on a synthetic fixture.
3. ✅ **Virtual file catalog** (`tools/virtual_feed_catalog.py`) — discovers
   `<stem>_{trd,prl}.csv` pairs and exposes one virtual file each (`readdir` /
   `getattr` / size / read). 5/5 tests.
4. ✅ **FUSE adapter** (`tools/virtual_feed_fuse.py`) — `VirtualFeedFS` holds the pure
   `getattr`/`readdir`/`read` logic (8/8 tests, no mount needed); `mount()` lazily
   imports `fusepy` and mounts read-only. **The only step left is the literal mount,
   which needs a Linux + FUSE box** (see below).

## Mounting (the one remaining step — on a Linux + FUSE box)

Everything above is built and tested on the Mac without FUSE. To actually mount so
Strategy Studio reads the virtual files, use the **Linux VM** or **WSL2 on the
Windows rig** (both are real Linux with FUSE):

```bash
pip install fusepy                 # + ensure libfuse is present
mkdir -p /mnt/iexfeed
python3 tools/virtual_feed_fuse.py server/dataloaders/example_data/iex_20261103 /mnt/iexfeed
# then: ls /mnt/iexfeed  ->  aapl_1000_1005.txt  slice10k_all.txt
#       Strategy Studio reads /mnt/iexfeed/<name> directly; bytes decoded on demand
```

If `fusepy`/libfuse is missing, `mount()` raises a clear, actionable error rather
than a bare ImportError.

## The proof (same trick as OneTick-lite)

Read a virtual file straight through and assert the bytes are **identical to the
physical text-tick file** `convert()` produces. Byte-for-byte match = the virtual FS
is lossless. Testable on the Mac with zero FUSE — which is why the core is built
first.

## Later: truly "point at the pcap"

Piece #1 is backed by the parsed CSVs (the producer we already have). Swapping the
backing source to a direct **pcap → text-tick** streaming decoder (so nothing is
pre-parsed either) is a later step; the virtual-file interface above doesn't change.
