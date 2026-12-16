# NASDAQ TotalView-ITCH 5.0 parser (`nasdaq_parser_mt`)

A multithreaded parser for NASDAQ TotalView-ITCH 5.0 captures (MoldUDP64 over UDP). It writes the same two CSV files as the IEX parser, with the same leading columns, so the team's tools that read the IEX CSVs read these too.

ITCH is order-by-order (Level 3): it reports each order's add, execution, cancel, delete and replace. IEX DEEP sends price-level totals directly. This parser rebuilds every stock's order book and writes a price-level row each time the total displayed size at a price changes. That gives the same kind of `_prl.csv` that IEX produces.

- Source: [`src/nasdaq_parser_mt.cpp`](src/nasdaq_parser_mt.cpp)
- Shared input and threading code: [`../common/mt_common.h`](../common/mt_common.h)
- Tests: `server/tests/test_cme_nasdaq_parsers.py` (synthetic, no data needed) and `server/tests/ref_nasdaq_decoder.py` (a Python reference decoder)

The older `src/danny-pcap-decoder/` and `src/rishi-pcap-decoder/` (Fall 2024) only dump messages.

## Build and run
```
cd server/parsers/NASDAQ_ITCH/src
make                 # Linux;  Windows (MSYS2 UCRT64 on PATH): mingw32-make
./nasdaq_parser_mt.out <input> <output_prefix> <ALL | symbols.txt> [options]
```
`<input>` can be:
- a `.pcap` or `.pcap.zst` file
- a directory, whose files are read in name order
- `@list.txt`, a file listing one path per line

The parser reads the compressed `.pcap.zst` files directly. The March 4, 2025 day is 28 GB compressed and 103 GiB once decompressed, so this saves unpacking it first.

**Seekable `.zst` (faster).** A normal `.zst` file is one zstd frame, which only one thread can decompress, at about 1 GB/s. `make seekable` builds `make_seekable` (source: [`../common/make_seekable.cpp`](../common/make_seekable.cpp)), which rewrites a capture as many 16 MB frames plus a seek table:
```
./make_seekable.out in.pcap.zst out.pcap.zst      # or in.pcap; options: --frame-mb 16 --level 3 --threads N
```
- The parser then decompresses each file on `--zstd-threads` threads.
- The output is still a normal `.zst` file: `zstd -d` gives back the original bytes.
- The files are about the same size: 6.5 GB instead of 6.7 GB for the six busiest files.
- Frames end on pcap record boundaries, so the decompressing threads also find the records, and the reader only has to hand out batches.
- On the busiest hour with a 5-symbol file, it runs 5.3× faster with `--zstd-threads 8` and 6.8× with 16. The full March 4 session takes 21 s instead of 115 s with a 5-symbol file, and 107 s instead of 189 s with ALL (see [results](../MULTI_EXCHANGE_RESULTS.md#faster-input-workers-and-output)).

**Start at the session's first file.** Books are rebuilt from the session start, which also sends the stock directory. For the March 4 data, that's `...T080000.pcap.zst` (3:00 AM ET). The `T000000`–`T010000` files are the last hour of the March 3 session.

- **Starting mid-session:** executions and cancels of orders added earlier can't be matched. The parser counts them as "unknown order refs" and writes no rows for them.
- **Several sessions in one input:** the parser resets the books at each change of MoldUDP64 session.

| Option | Default | |
|---|---|---|
| `--threads N` | min(8, cores) | book-building workers |
| `--mergers M` | 2 | threads that merge the workers' rows back into feed order |
| `--indexers K` | N/2 | threads that parse each batch once into a per-message index, so a worker touches only its own stocks' messages; 0 = every worker parses every packet (the old way) |
| `--rebalance-batches R` | 16 | move stocks between workers by recent load every R batches; 0 = fixed split |
| `--zstd-threads K` | 4 | input threads: they decompress `.zst` files (several files, or the frames of a seekable file, at once) and read plain pcap in 4 MiB pieces. Use 8–16 for seekable files |
| `--zstd-buffer-mb M` | 24 | how far ahead each zstd thread may decompress. `2048` lets the next files decompress while the current one is read: 2× faster on the full NASDAQ day, at about 9 GB of memory |
| `--batch-bytes B` | 4 MiB | input per batch |
| `--pool P` | 2N+8 | batches in flight |
| `--io MODE` | auto | `auto`: batches point straight into the data the input threads decompressed or read (no copy). `read`: the reader copies everything (the old way; plain pcap on one thread). `mmap`: as `auto`, and memory-map plain pcap. Faster only when the file is already in the page cache; on Windows it is slower (see [results](../MULTI_EXCHANGE_RESULTS.md#zero-copy-input-and-worker-side-message-numbering)) |
| `--cpus LIST` | | pin reader, writer, then workers |

## Output
`<prefix>_trd.csv`:

| Column | Meaning |
|---|---|
| Packet Capture Time | pcap timestamp, ns since the epoch |
| Send Time | the ITCH timestamp converted to ns since the epoch (US Eastern midnight + Raw Timestamp). MoldUDP64 has no packet send time |
| Message ID | MoldUDP64 sequence number of the message: the feed's own message number, 1 at the session start |
| Raw Timestamp | the ITCH timestamp as sent: ns after midnight US Eastern |
| Tick Type | the ITCH message: `E` execution, `C` execution with price, `P` trade against a hidden order, `Q` cross |
| Symbol | from the stock directory (R); if there's none, the message's stock field |
| Size, Price | shares, and price as an exact 4-decimal number. For `E`, the resting order's price; for `C`, the execution price |
| Trade ID | ITCH match number |
| Sale Condition | `EXECUTED`; `EXECUTED_WITH_PRICE\|PRINTABLE` or `\|NON_PRINTABLE`; `NON_DISPLAYED`; `CROSS_OPENING`, `CROSS_CLOSING`, `CROSS_HALT_IPO`, `CROSS_INTRADAY` or `CROSS_EXTENDED_CLOSE` |
| Side | side of the resting order: `B` or `S` (empty for crosses) |

Non-printable `C` executions are counted in a cross, so leave them out when summing volume. Broken trades (`B`) are counted in the summary but not written.

`<prefix>_prl.csv` has one row per change of a price level's total displayed size:

| Column | Meaning |
|---|---|
| first four | as above |
| Tick Type | the ITCH message that changed the level: `A`/`F` add, `E`/`C` execution, `X` cancel, `D` delete, `U` replace |
| Price | the level's price (4 decimals) |
| Size | total displayed shares at that price after the message; 0 = the level is gone |
| Record Type | `R`, or `Z` when Size is 0 (as in the IEX output) |
| Flag | 1 = the book is consistent. A replace (`U`) writes two rows, the old level (0) then the new level (1); every other message writes one row with 1 |
| ASK | 0 bid, 1 ask |
| Num Orders | orders resting at that price after the message |

## Design
An execution, cancel, delete or replace names its order only by reference number, so the parser must keep every live order. That makes ITCH stateful, unlike IEX and CME, where each message decodes on its own.

**Book state is split by stock, into virtual shards.**
- Every ITCH message carries its stock locate code. Locate *L* belongs to virtual shard `L % 256`.
- Each virtual shard holds its stocks' orders and price levels in its own hash tables: open addressing with backward-shift deletion, no locks.
- At any moment exactly one worker owns each virtual shard, and only that worker touches it.
- Each batch goes to every worker, in order. Each worker handles only the messages for shards it owns.

**Each batch is parsed once (indexers).** Before, every worker parsed every packet of every batch to find its own messages. On the busiest hour that was 7 s per worker, even with a 5-symbol filter.
- Indexer threads (`--indexers`) parse each batch once, several batches at a time. For each message they record its virtual shard (one byte), where it is, and its packet. They also work out the whole-feed figures (message count, gaps).
- A worker then scans the one-byte shard IDs and handles only its own messages. With a symbol file it also skips shards that hold none of the wanted stocks.
- Directory messages (R) still go to every worker, at their place in the feed.
- A batch with anything unusual falls back to the full parse by every worker: a second feed address or session, a malformed block, or a short message.

**Rebalancing.** Trading is very uneven: QQQ alone is 3% of the price-level rows. With a fixed `locate % N` split, the busiest of 8 workers drew 1.84× the average load and set the pace.
- Every 16 batches (`--rebalance-batches`), all workers meet at a barrier before the batch.
- The last worker to arrive moves virtual shards from the busiest worker to the least busy one, using each shard's recent message count.
- A move is only a change of owner: the shard's tables stay where they are, so nothing is copied.
- The output can't change, because rows are merged by message index whichever worker produced them. Tests force a rebalance at every batch and still get byte-identical output.

**Output is merged back into feed order.**
- Each output row records the index of the message that produced it.
- The last worker to finish a batch hands it to a merger thread. The merger interleaves the N workers' rows in feed order.
- So the output is byte-identical whatever the thread count.
- The writer then writes the batches in order.

```
                 +--> [indexer x K] (parse the batch once) --+
[reader] --batch-+                                           v
                 +--> every worker's queue (in order): wait for the index, handle own messages
                       --last to finish--> [merger x M] --> [writer]
   ^  input: --zstd-threads threads decompress files / seekable frames, or read plain pcap ranges
```

Other details:
- **Packet validation.** A packet is accepted only if:
  - its MoldUDP64 message block adds up exactly
  - its session ID is printable
  - it goes to the feed's multicast address, which is fixed by the first valid packet

  Stray UDP traffic therefore can't fake a session change and wipe the books.
- **Sequence checks.** Gaps in the MoldUDP64 sequence and session changes are reported in the summary.
- **Row text** is written through a pointer into room reserved once per row, rather than with a dozen string appends: 7% faster on the busiest hour.

## Verification
**Pre-market, 08:00–09:30 UTC on March 4 (404 MB, 3.77M messages):**
- **Python reference decoder:** byte-identical output, with 54,151 trades and 3,596,710 price-level rows.
- **Thread counts:** 1, 2, 3, 5 and 16 threads, 1–3 mergers and 4 KB batches all give byte-identical output.
- **Input formats:** `.zst` input matches the decompressed `.pcap` exactly, with 0 to 8 decompression threads.

**Session start through the 9:30 ET open (40 files, 100.6M messages):**
- **Python reference decoder:** byte-identical output, with 1,914,561 trades and 110,012,242 price-level rows. This holds both before and after rebalancing was added.
- **Market sense:** for AAPL, MSFT, NVDA, META and GOOGL, the rebuilt book was never crossed or locked after 9:30:01 ET, in 1.52M checks.

**Full session (1.29B messages):** 0 gaps, 0 unknown order references, 0 over-executions.

Full-day results: [`../MULTI_EXCHANGE_RESULTS.md`](../MULTI_EXCHANGE_RESULTS.md).
