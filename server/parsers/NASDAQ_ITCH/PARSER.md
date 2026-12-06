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

**Start at the session's first file.** Books are rebuilt from the session start, which also sends the stock directory. For the March 4 data, that's `...T080000.pcap.zst` (3:00 AM ET). The `T000000`–`T010000` files are the last hour of the March 3 session.

- **Starting mid-session:** executions and cancels of orders added earlier can't be matched. The parser counts them as "unknown order refs" and writes no rows for them.
- **Several sessions in one input:** the parser resets the books at each change of MoldUDP64 session.

| Option | Default | |
|---|---|---|
| `--threads N` | min(8, cores) | book-building workers |
| `--mergers M` | 2 | threads that merge the workers' rows back into feed order |
| `--rebalance-batches R` | 16 | move stocks between workers by recent load every R batches; 0 = fixed split |
| `--zstd-threads K` | 4 | background decompression; files are decompressed in parallel |
| `--zstd-buffer-mb M` | 24 | how far ahead each zstd thread may decompress. `2048` lets the next files decompress while the current one is read: 2× faster on the full NASDAQ day, at about 9 GB of memory |
| `--batch-bytes B` | 4 MiB | input per batch |
| `--pool P` | 2N+8 | batches in flight |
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
- Each batch goes to every worker, in order. Each worker walks the whole batch and handles only the messages for shards it owns.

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
[reader] --batch--> every worker's queue (in order) --last to finish--> [merger x M] --> [writer]
   ^  zstd: K background threads decompress the next files in parallel
```

Other details:
- **Packet validation.** A packet is accepted only if:
  - its MoldUDP64 message block adds up exactly
  - its session ID is printable
  - it goes to the feed's multicast address, which is fixed by the first valid packet

  Stray UDP traffic therefore can't fake a session change and wipe the books.
- **Sequence checks.** Gaps in the MoldUDP64 sequence and session changes are reported in the summary.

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
