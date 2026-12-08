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

1. **Lazy text-tick file for IEX** — `read(offset, size)` over the generated
   text-tick bytes, backed by a line-offset index so any byte range is served without
   re-generating from scratch. Random access = what FUSE needs; sequential is the
   easy subset. *No FUSE, no symbology — testable on the Mac now.* ← **piece #1**
2. **Symbology map** `instrument_id → symbol` from CME/Databento definition records.
   Standalone + tested; also feeds Will's CME/NASDAQ lane. IEX path is a no-op.
3. **Virtual file catalog** — list the virtual files (per symbol/day) and their
   sizes: the `readdir` / `getattr` logic.
4. **FUSE wrapper** (`fusepy`) — thin `getattr`/`readdir`/`open`/`read` calling 1–3.
   Added last, on the Linux VM (macFUSE optional on the Mac).

## The proof (same trick as OneTick-lite)

Read a virtual file straight through and assert the bytes are **identical to the
physical text-tick file** `convert()` produces. Byte-for-byte match = the virtual FS
is lossless. Testable on the Mac with zero FUSE — which is why the core is built
first.

## Later: truly "point at the pcap"

Piece #1 is backed by the parsed CSVs (the producer we already have). Swapping the
backing source to a direct **pcap → text-tick** streaming decoder (so nothing is
pre-parsed either) is a later step; the virtual-file interface above doesn't change.
