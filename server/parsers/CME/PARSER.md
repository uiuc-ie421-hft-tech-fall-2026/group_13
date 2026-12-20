# CME MDP 3.0 parser (`cme_parser_mt`)

A multithreaded parser for CME Globex MDP 3.0 captures. It writes the same two CSV files as the IEX parser, with the same leading columns. So the team's tools that read the IEX CSVs read these too, for example `tools/csv_to_text_tick.py`, which uses Message ID, Packet Capture Time, Send Time, Price, Size, Flag and ASK.

- Source: [`src/cme_parser_mt.cpp`](src/cme_parser_mt.cpp)
- Shared input and threading code: [`../common/mt_common.h`](../common/mt_common.h)
- Tests: `server/tests/test_cme_nasdaq_parsers.py` (synthetic, no data needed) and `server/tests/ref_cme_decoder.py` (a Python reference decoder)

The older `CME_parser_manual/` and `CME_parser_with_headers/` (Fall 2024) only dump messages. They don't produce trade or price-level files.

## Build and run
```
cd server/parsers/CME/src
make                 # Linux;  Windows (MSYS2 UCRT64 on PATH): mingw32-make
./cme_parser_mt.out <input> <output_prefix> <ALL | symbols.txt> [options]
```
- `<input>` can be:
  - a `.pcap` or `.pcap.zst` file
  - a directory, whose `.pcap` and `.pcap.zst` files are read in name order
  - `@list.txt`, a file listing one path per line
- Both microsecond and nanosecond pcap work.
- `symbols.txt` lists one instrument per line, either a symbol (`ESH5`) or a numeric SecurityID.

| Option | Default | |
|---|---|---|
| `--threads N` | min(8, cores) | decode worker threads |
| `--batch-bytes B` | 4 MiB | input per batch |
| `--pool P` | 2N+4 | batches in flight (bounds memory) |
| `--zstd-threads K` | 4 | input threads: they decompress `.zst` files (several files, or the frames of a seekable file, at once) and read plain pcap in 4 MiB pieces |
| `--zstd-buffer-mb M` | 24 | how far ahead each input thread may decompress. A bigger buffer lets the next files decompress while the current one is read; it only helps with several single-frame `.zst` files (one thread decompresses each) |
| `--io MODE` | auto | `auto`: batches point straight into the data the input threads decompressed or read (no copy). `read`: the reader copies everything (the old way; plain pcap on one thread). `mmap`: as `auto`, and memory-map plain pcap. Faster only when the file is already in the page cache; on Windows it is slower (see [results](../MULTI_EXCHANGE_RESULTS.md#zero-copy-input-and-worker-side-message-numbering)) |
| `--secdef FILE` | | CME `secdef.dat` (FIX tag=value; tag 48 SecurityID, 55 Symbol) for instrument names |
| `--no-def-scan` | | skip the quick first pass that collects instrument definitions from the capture |
| `--cpus LIST` | | pin reader, writer, then workers |

`.zst` support needs libzstd at build time: `mingw-w64-ucrt-x86_64-zstd` on MSYS2, `libzstd-dev` on Debian/Ubuntu. The Makefile detects it; `make ZSTD=0` builds without it.

**Seekable `.zst`.** `make seekable` builds `make_seekable`, which rewrites a capture as 16 MB zstd frames plus a seek table (`./make_seekable.out in.pcap out.pcap.zst`). The parser then decompresses one file on several threads: the 1 GB capture takes 0.66 s instead of 1.87 s as a single-frame `.zst`. `zstd -d` still reads the file. See [`../NASDAQ_ITCH/PARSER.md`](../NASDAQ_ITCH/PARSER.md#build-and-run).

## Output
`<prefix>_trd.csv` has one row per trade entry of `MDIncrementalRefreshTradeSummary48`:

| Column | Meaning |
|---|---|
| Packet Capture Time | pcap timestamp, ns since the epoch |
| Send Time | MDP packet header `SendingTime`, ns since the epoch |
| Message ID | 1-based count of every SBE message in the input, all templates and schemas (the same idea as the IEX Message ID) |
| Raw Timestamp | `TransactTime` of the message, ns since the epoch |
| Tick Type | `T` |
| Symbol | instrument name from a definition, else the SecurityID |
| Size | `MDEntrySize` |
| Price | `MDEntryPx`, exactly as sent (see **Prices** below) |
| Trade ID | `MDTradeEntryID` |
| Sale Condition | `BUY_AGGRESSOR` / `SELL_AGGRESSOR` / `NO_AGGRESSOR`, plus `\|DELETE` for a trade cancel |
| Security ID, Num Orders, Rpt Seq | `SecurityID`, `NumberOfOrders` (empty if null), `RptSeq` |

`<prefix>_prl.csv` has one row per entry of `MDIncrementalRefreshBook46` (market by price). Each row is the new state of one book level:

| Column | Meaning |
|---|---|
| first four | as above |
| Tick Type | `PRL`, or `RESET` for a book reset (entry type J; Price and Size are 0) |
| Price, Size | `MDEntryPx`, and `MDEntrySize` = total quantity at the level (empty if null) |
| Record Type | update action: `N` new, `C` change, `D` delete, `T` delete thru, `F` delete from, `O` overlay, `J` reset |
| Flag | 1 on the last entry of a message that ends an event (MatchEventIndicator EndOfEvent), else 0. Same meaning as IEX: 1 = the book is consistent |
| ASK | 0 bid, 1 offer |
| Security ID | `SecurityID` |
| Price Level | `MDPriceLevel` (1 = top of book). MBP levels shift on New/Delete, so rebuilding a book needs this column |
| Num Orders | `NumberOfOrders` (empty for the implied book) |
| Book | `O` outright, `I` implied |
| Rpt Seq | per-instrument sequence number |

**Prices.** CME sends prices in Globex units. For many products these aren't the conventional price. In the Feb 13, 2025 capture, gold trades as `295425`, which is $2,954.25. Multiply by the instrument's DisplayFactor (in `secdef.dat`, tag 9787) to get the conventional price.

**Symbols.** The capture holds only the incremental feeds. The instrument-definition loop is a separate channel and wasn't recorded, so it contains only 48 spread definitions that were created during the session. Every other instrument shows its SecurityID. For names, pass CME's `secdef.dat` for the capture date with `--secdef`.

**Not decoded:** market-by-order data (template 47 and the order-ID groups inside 46/48), statistics (49, 51), volume (37), and messages from other SBE schemas. The capture also carries schema 5 and schema 7 feeds; these are counted, not decoded.

## Design
Every MDP book message carries the level's total size, so messages can be decoded independently. The parser therefore uses the IEX pipeline unchanged:
```
[reader] --work_q--> [worker x N] --done_q--> [writer, batches in file order] --free_q--> reader
```
- **Definition scan:** a first pass over the input collects instrument definitions (last one wins). The reader hands batches to N scanner threads; each batch's definitions are applied in feed order at the end. Its input buffers are kept for the main pass, whose input then starts with memory that's already mapped.
- **Reader:** cuts the input into 4 MiB batches of whole pcap records. A batch points into the data the input threads decompressed or read, so nothing is copied. For seekable files the input threads also find the record boundaries, so the reader just picks them.
- **Workers:** count the messages in their batch, take the batch's first Message ID in batch order, then decode the batch into their own buffers. Message IDs number every message from the start of the input, so a batch's first ID is the count of all messages before it. Each worker waits only for the batch before it to take its IDs, a short wait because counting is much quicker than decoding. Batches leave the work queue in order, so that batch is always with a worker already counting it: no deadlock. The reader used to do this counting.
- **Writer:** writes the batches in order.
- **Packet validation:** a packet counts as MDP only if its whole message chain is valid. Each message size must be at least 10 bytes, lie inside the payload, and the chain must end exactly at the payload end. Other UDP traffic in the capture (DHCP broadcasts, for example) is skipped and counted.
- **Gap check:** each channel's packet sequence (`MsgSeqNum`) is checked for gaps across batches.

## Verification (2025-02-14 04:10 UTC capture, 1.0 GB, 1.55M packets)
- **Python reference decoder:** byte-identical output, with 2,936 trades and 8,356,978 price-level rows.
- **Thread counts:** 1, 2, 4 and 16 threads, plus 4 KB batches, all give byte-identical output.
- **Book rebuild from the price-level rows:**
  - 0 crossed outright books in 259,281 end-of-event checks
  - 0 out-of-order top-3 levels on instruments with 10-level books
  - RptSeq always increases per instrument
- **Channels:** 55 MDP channels; 0 missing and 0 out-of-order packets.

Speed: see [`../MULTI_EXCHANGE_RESULTS.md`](../MULTI_EXCHANGE_RESULTS.md).
