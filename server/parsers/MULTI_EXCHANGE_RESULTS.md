# CME and NASDAQ parsers: correctness checks and speed

Parsers: [`CME/PARSER.md`](CME/PARSER.md) (`cme_parser_mt`) and [`NASDAQ_ITCH/PARSER.md`](NASDAQ_ITCH/PARSER.md) (`nasdaq_parser_mt`). Both write the IEX parser's CSV format.

## Data
| Feed | Capture | Size | Contents |
|---|---|---|---|
| CME Globex MDP 3.0 | `dc3-glbx-a-20250214T041000.pcap` (2025-02-13 22:10–22:20 CT, feed A) | 1.0 GB, 1.55M packets | 2.18M SBE messages: 1.68M MDP 3.0 (book 46, order book 47, trades 48, ...), 0.50M from two other CME schemas |
| NASDAQ TotalView-ITCH 5.0 | `ny4-xnas-tvitch-a-20250304T*.pcap.zst`, 103 ten-minute files | 28.4 GiB compressed, 103 GiB as pcap | The March 4, 2025 session from its start (08:00 UTC, 3 AM ET) to 23:59 UTC, plus the last hour of the March 3 session (00:00–01:10 UTC) |

## Correctness
**Both parsers:**
- **Synthetic test:** `server/tests/test_cme_nasdaq_parsers.py` passes 50/50 on Windows. Every expected row is written out by hand. On Linux (WSL2, gcc 15.2) the 33 cases that need no `zstd` tool pass with the ThreadSanitizer builds.
- **ThreadSanitizer:** no warnings, on the synthetic test and on real data.
  - NASDAQ: 9 `.zst` files, 3 decompressor threads, 392 batches; on Dec 15, 30 MB slices as pcap, `.zst` and seekable `.zst`, 0–8 indexers.
  - CME: the full 1 GB capture; on Dec 15, a 30 MB slice in the same four forms.
  - Dec 15: 32 runs, plus 56 repeated runs of the input-heavy cases. They found a use-after-free, now fixed (see below).
- **Thread counts:** output is byte-identical at every thread count tried (1–16), every merger count, and batches down to 64 bytes.
- **NASDAQ rebalancing:** output stays byte-identical with the stock-to-worker rebalancing forced at every batch. On the pre-market data that was 6,161 rebalances moving 9,582 shards, and the synthetic test also forces it.
- **Platforms:** the Linux output hash equals the Windows output hash.

**CME** (the full 1 GB capture):
- **Python reference decoder** (`server/tests/ref_cme_decoder.py`): byte-identical output.
  - ALL: 2,936 trades and 8,356,978 price-level rows.
  - A 4-instrument filter (3 SecurityIDs and 1 spread name): 43 trades and 61,292 price-level rows.
- **Book rebuild from the price-level rows:**
  - 0 crossed outright books in 259,281 end-of-event checks
  - 0 out-of-order top-3 levels for the 562 instruments with 10-level books
  - RptSeq always increases per instrument
- **Channels:** 55 MDP channels, 0 missing packets, 0 out-of-order packets. The 88 non-MDP packets (DHCP and port 10004) are skipped.

**NASDAQ:**
- **Python reference decoder** (`server/tests/ref_nasdaq_decoder.py`), byte-identical output:

  | Window | Messages | Trades | Price-level rows |
  |---|---|---|---|
  | Pre-market, 08:00–09:30 UTC | 3.77M | 54,151 | 3,596,710 |
  | Same, `sym.txt` filter | | 4,088 | 57,735 |
  | Session start through the 9:30 ET open (08:00–14:40 UTC, 40 files) | 100.6M | 1,914,561 | 110,012,242 |

- **Full session** (96 files, 1,288,029,673 messages):
  - 0 MoldUDP64 gaps
  - 0 unknown order references, 0 over-executions, 0 duplicate references
- **Market sense:** for AAPL, MSFT, NVDA, META and GOOGL after the open (09:30:01–09:40 ET), the rebuilt book was never crossed and never locked, in 1,524,348 end-of-event checks. Prices match the day (AAPL $238.30 / $238.38 at 9:40 ET).
- **`.zst` input** gives output identical to the decompressed `.pcap`, with 0 to 8 decompressor threads.

## Speed
**Laptop:** Intel Core Ultra 7 155H (6 P-cores, 8 E-cores, 2 LP E-cores, 22 threads), 31.5 GB RAM, NVMe SSD, Windows 11, MSYS2 g++ 13.2, **on AC power**. Each time is the median of 2–3 runs unless marked. The output was identical in every run.

### NASDAQ, full March 4 session (96 `.zst` files, 110.3 GB as pcap, 1,288,029,673 messages)
| Symbols | Options | Wall | Throughput | Peak memory | Rows written |
|---|---|---|---|---|---|
| ALL | defaults (8 workers) | 178.3 s (1 run) | 619 MB/s, 7.2M msgs/s | 1.5 GB | 25.8M trades, 1.65B price levels (154 GB of CSV) |
| `sym.txt` (5) | defaults | 109.7 s (1 run) | 1,005 MB/s, 11.7M msgs/s | 0.46 GB | 1.23M trades, 43.2M price levels |
| `sym.txt` (5) | `--zstd-buffer-mb 2048` | **52.7 s** (1 run) | **2,094 MB/s, 24.5M msgs/s** | 9.0 GB | same |

On battery, the `sym.txt` default run took 190.6 s. For the Dec 15 build, and the same day as seekable `.zst` (21 s with `sym.txt`, 107 s ALL), see [the full session below](#full-march-4-session-final-build).

### NASDAQ: worker scaling
Session start through the open: 40 files as plain `.pcap`, 9.95 GB, 100.6M messages, ALL symbols (1.9M trades and 110M price levels, 10 GB of CSV).

| Workers | Wall | Speedup | Busiest worker | Average worker | Reader busy | Peak memory |
|---|---|---|---|---|---|---|
| 1 | 31.26 s | 1.0× | 31.2 s | 31.2 s | 5.4 s | 0.56 GB |
| 2 | 18.61 s | 1.68× | 18.2 s | 18.2 s | 7.5 s | 0.66 GB |
| 4 | 12.01 s | 2.60× | 11.0 s | 10.9 s | 9.3 s | 0.75 GB |
| 8 | **10.37 s** | **3.01×** | 7.4 s | 7.1 s | 10.1 s | 0.93 GB |
| 12 | 10.54 s | 2.97× | 6.2 s | 6.1 s | 10.5 s | 1.13 GB |
| 16 | 10.76 s | 2.91× | 5.9 s | 5.7 s | 10.6 s | 1.28 GB |
| 4, rebalancing off | 13.92 s | 2.25× | 13.8 s | 10.4 s | 8.2 s | 0.75 GB |
| 8, rebalancing off | 10.68 s | 2.93× | 9.9 s | 7.0 s | 10.0 s | 0.89 GB |
| 16, rebalancing off | 10.72 s | 2.92× | 8.3 s | 5.4 s | 10.3 s | 1.31 GB |

- **Rebalancing keeps the busiest worker within about 5% of the average.** With the fixed split it was 33–55% above the average.
- **At 4 workers, rebalancing makes the run 14% faster.**
- **From 8 workers on, the single reader thread is the limit.** It cuts the input into batches, at about 1 GB/s while the run writes 10 GB of output. More workers then add only memory. (Before Dec 15. Plain pcap is now read by several threads; see [below](#faster-input-workers-and-output).)
- The same window read from `.zst`, 8 workers: 12.9 s.

### NASDAQ: zstd lookahead
The six busiest files (14:30–15:30 UTC, 26 GB as pcap), `sym.txt`:

| `--zstd-buffer-mb` | Wall | Throughput | Peak memory |
|---|---|---|---|
| 24 (default) | 25.7 s | 1,011 MB/s | 0.26 GB |
| 512 | 25.1 s | 1,036 MB/s | 2.3 GB |
| 2048 | 18.1 s | 1,435 MB/s | 8.8 GB |
| 2048, 6 zstd threads | 19.0 s | 1,365 MB/s | 13.1 GB |

**Why the lookahead matters**
- Each ten-minute file is one zstd frame, so one thread decompresses it, at about 0.6–1.3 GB/s depending on the core and the load.
- With a small buffer, only the file being read is decompressed; the threads for the next files stop after 24 MB.
- A 2 GB buffer lets the next files decompress while the current one is read. On the full day, where most files are under 2 GB decompressed, that doubles the speed.
- Use it where memory allows. On the Linux box, `--zstd-buffer-mb 2048` costs about 9 GB.

### CME (1.0 GB capture, ALL; definition scan included)
| Workers | 1 | 2 | 4 | 8 | 16 | 8, `--no-def-scan` |
|---|---|---|---|---|---|---|
| Wall | 1.90 s | 1.16 s | 0.77 s | **0.64 s** | 0.68 s | 0.47 s |
| Speedup | 1.0× | 1.64× | 2.47× | 2.97× | 2.79× | |
| Peak memory | 86 MB | 109 MB | 150 MB | 232 MB | 385 MB | |

- **The instrument-definition first pass takes 0.18 s** (it reads the file once more; 0.13 s since Dec 15). Skip it with `--no-def-scan` when `--secdef` supplies the names, or when SecurityIDs are enough.
- **8 workers, without the first pass:** 2.2 GB/s.
- **From 8 workers on, the reader is the limit,** as with IEX, at about 0.35 s of work per GB. Almost all of that is `read()` copying the file in; counting messages was only about 0.02 s of it (moved to the workers on Dec 15, below).

## Zero-copy input and worker-side message numbering
Dec 15, 2026. Same laptop, on AC power. Medians; runs alternated old/new, because a long all-core run heats the laptop and slows whatever runs next.

**What changed**
- **Zero-copy `.zst` input** (`--io auto`, the default): a batch points straight into the chunk its decompressor thread wrote, so the reader no longer copies every byte.
  - A record that runs past the end of a chunk is joined up in the next chunk's 64 KiB headroom, so the decompressor threads are not touched. An earlier version cut records on the decompressor thread instead; that was 5% slower, because with one zstd frame per file that thread is the bottleneck.
  - A record longer than the headroom switches that file to copying.
- **`--io mmap`** memory-maps plain pcap. It is opt-in, as for IEX.
- **CME Message IDs** are numbered by the workers: each counts its batch, then takes its first ID in batch order. The reader no longer walks every message.

**Output:** byte-identical to the previous build in every case tried:
- CME 1 GB capture, plain and `.zst`, 1–16 threads, batches down to 64 bytes
- NASDAQ pre-market (9 files), `.zst` and plain, 1–16 threads, forced rebalancing, 100-byte batches
- truncated, corrupt-length, cut-off zstd and pcapng files: same warnings and errors as before
- ThreadSanitizer (WSL2, gcc 15.2): 16/16 runs clean, Linux output equal to Windows

**Speed and memory**

| Run | Before | After | Peak memory, before → after |
|---|---|---|---|
| CME 1 GB pcap, 8 workers | 0.715 s | 0.698 s | — |
| CME 1 GB pcap, `--no-def-scan` | 0.512 s | 0.487 s | — |
| CME 1 GB pcap, `--io mmap` | | 1.13 s | — |
| CME 1 GB `.zst` (one file) | 1.89 s | 1.93 s | — |
| NASDAQ pre-market, 9 `.zst` files, ALL | 0.400 s | 0.411 s | 487 → 416 MB |
| NASDAQ busiest hour, 6 `.zst` files, `sym.txt` | 27.8 s | 27.6 s | 263 → 187 MB |
| Same, `--zstd-buffer-mb 1024` | 23.7 s | 23.7 s | 4,462 → 4,526 MB |

**What this shows**
- **CME numbering:** 2–5% faster. The CME reader's time is almost all `read()` copying the file from the page cache, at about 2.7 GB/s; the message count was a small part of it.
- **`.zst` input:** no speed change, but 15–30% less memory, because batches no longer need their own copy of the input. The reader is waiting for decompression, not copying: one thread decompresses each file at about 1 GB/s.
- **`--io mmap`:** on Windows it is 60% slower than `read()` (CME 1.13 s vs 0.70 s), as the IEX parser found. Keep it off here; measure it on the Linux box, where IEX's mmap won with a cached file.
- **Next steps:** the limits are now decompression for `.zst` and `read()` for plain pcap. The ideas that address them are reading several files at once and re-compressing the captures as multi-frame zstd, so that one file decompresses on several threads. Both are done in the next section.

## Faster input, workers and output
Dec 15, 2026. Same laptop, on AC power, same method: medians, old and new runs alternated. Each idea was measured on its own against the build before it, and kept only if it was faster.

**What was tried**

| # | Idea | Measured (before → after) | Kept? |
|---|---|---|---|
| 1 | Zero-copy batches (above) | The ideas below depend on it. Copying again (`--io read`) in the final build: busiest hour, seekable, `sym.txt`, 4.30 → 7.73 s; CME seekable 0.69 → 0.81 s | yes |
| 2 | Input threads read plain pcap in 4 MiB pieces (`--zstd-threads` of them), and decompress several `.zst` files at once | NASDAQ pre-market, plain pcap, ALL: 0.384 → 0.306 s. CME `--no-def-scan`: reader 0.33 → 0.15 s, but the writer is then the limit | yes |
| 4 | Seekable `.zst`: `make_seekable` writes 16 MB frames plus a seek table; the input threads decompress one file's frames in parallel | NASDAQ busiest hour (six files), `sym.txt`: 28 → 8 s at first, 4.1 s with the two items below | yes |
| 4b | Seekable frames end on pcap record boundaries, so the input threads also find the records while the data is in cache. The reader just picks batch ends from that list | Busiest hour, `sym.txt`, 12 input threads: 5.82 → 4.45 s; 16 threads: 5.87 → 4.10 s. Without it the reader was stuck at about 5.6 s however many threads decompressed | yes |
| 5 | NASDAQ indexers: each batch is parsed once, into a one-byte shard ID per message, instead of by every worker | Busiest hour, seekable, `sym.txt`: 7.98 → 5.60 s (worker busy 7.2 → 0.27 s). Two busy files, ALL: 5–10% faster (worker busy 8.6 → 7.6 s). Pre-market plain pcap: 0.318 → 0.284 s. Pre-market `.zst`: no change | yes |
| 6 | Prefetch each message's order and price level a few messages ahead | No change: 8.96 vs 8.99 s on two busy files, ALL. Measured cycle counts show the time goes to book updates and row text, not cache misses | no |
| 6b | Write each CSV row through a pointer into room reserved once (`RowWriter`), instead of about 20 string appends | Two busy files, ALL: 9.7 → 9.0 s (worker busy 7.5 → 6.9 s). Same bytes | yes |
| 7 | CME Message IDs counted by the workers (above) | 2–5% | yes |
| 8 | CME definition scan on N threads; its input buffers kept for the main pass | CME 1 GB pcap: 0.659 → 0.625 s (scan 0.185 → 0.13 s); seekable: 0.698 → 0.661 s; single-frame `.zst`: no change | yes |
| 3 | Faster writer: several threads writing parts of the file, or unbuffered writes | 1 GB test file: 1 thread 0.26 s, 2 threads 0.28 s, 4 threads 0.30 s; unbuffered 0.24–0.30 s. Writing to the OS cache is the limit (about 3.8 GB/s); only writing fewer bytes would help, and that changes the output | no |
| 9 | Profile-guided build (as for IEX) and `-march=native` | `-march=native`: within ±3% of `-O2`. PGO: no faster on any of four workloads, and 3–10% slower on two | no |

**Final build against the original (commit 027c868)**

| Run | Original | Now | Peak memory, original → now |
|---|---|---|---|
| CME 1 GB pcap, ALL | 0.646 s | **0.509 s** (−21%) | 232 → 322 MB |
| CME 1 GB pcap, `--no-def-scan` | 0.398 s | 0.380 s | 232 → 326 MB |
| CME 1 GB as one-frame `.zst` | 1.80 s | 1.81 s | 260 → 216 MB |
| CME 1 GB as seekable `.zst`, `--zstd-threads 8` | (1.80 s as one frame) | **0.57 s** | 469 MB |
| NASDAQ pre-market, 9 `.zst` files, ALL | 0.386 s | 0.355 s (−8%) | 490 → 442 MB |
| NASDAQ pre-market as plain pcap, ALL | 0.278 s | **0.223 s** (−20%) | 385 → 508 MB |
| NASDAQ pre-market as seekable `.zst`, `--zstd-threads 8` | | 0.25 s | 640 MB |
| NASDAQ busiest hour, 6 `.zst` files (26 GB as pcap), `sym.txt` | 28.0 s | 24.9 s (−11%) | 263 → 214 MB |
| Same files as seekable `.zst`, `--zstd-threads 8` | | **5.3 s** (5.3×) | 469 MB |
| Same, `--zstd-threads 16` | | **4.1 s** (6.8×) | 750 MB |
| NASDAQ two busy files, ALL (9 GB as pcap, 119M rows) | 11.6 s | 10.8 s (−7%) | 860 → 821 MB |
| Same files as seekable `.zst`, `--zstd-threads 8` | | **8.0 s** (1.45×) | 1,120 MB |

### Full March 4 session, final build
The 96 files from the session start (T080000–T235000; 1,288,029,673 messages, 110 GB as pcap), the original build against the final one. Output is byte-identical in every run (SHA-256 of both CSVs): 1,227,984 trades and 43,152,212 price levels with `sym.txt`, and 25,811,481 trades and 1,646,590,004 price levels (154 GB of CSV) with ALL.

| Symbols | Input and options | Original build | Final build | Peak memory, final |
|---|---|---|---|---|
| `sym.txt` (5) | original `.zst`, defaults | 114.9 s | 105.9 s | 0.46 GB |
| `sym.txt` | original `.zst`, `--zstd-buffer-mb 2048` | 59.5 s | 49.7 s | 9.1 GB |
| `sym.txt` | seekable `.zst`, `--zstd-threads 8` | | 24.4 s | 0.71 GB |
| `sym.txt` | seekable `.zst`, `--zstd-threads 16` | | **21.3 s** (5.2 GB/s) | 0.98 GB |
| ALL | original `.zst`, defaults | 181.1 s, 196.4 s | 194.9 s, 184.3 s | 1.53 GB |
| ALL | seekable `.zst`, `--zstd-threads 8` | | **107.2 s** | 1.70 GB |

- **`sym.txt`: 5.4× faster on seekable files** than the original build on the original files, and 2.8× faster than its 9 GB `--zstd-buffer-mb 2048` setting, in a ninth of the memory.
- **ALL: 1.76× faster on seekable files** (189 → 107 s). The workers (about 100 s busy each) and the writer (76 s, 1.4 GB/s of CSV) are now the limit.
- **ALL on the original files is unchanged** (about 189 s for both builds): one thread decompresses each file, and that sets the pace. Each build ran twice, in both orders. The second run of a pair was 12–14 s slower each time, after the first had just written 154 GB.
- **Converting the day:** about 3 minutes for the 96 files with `make_seekable` (22 threads); 29.5 GB instead of 30.5 GB.

**What this shows**
- **Re-compressing the captures as seekable `.zst` is the big gain.** The busiest hour with a symbol filter runs at 6.3 GB/s instead of 0.9 GB/s. Converting takes about 18 s for that hour (`make_seekable`, 22 threads), so it pays off from the first run. The files are about 3% smaller.
- **With seekable input, decompression is the limit** for filtered runs: the time keeps dropping up to 16 input threads.
- **For ALL runs the workers and the writer are the limit:** about 7 s of book updates and row text per worker on the two busy files, and the writer copying 10 GB of CSV into the OS cache.
- **Memory:** plain pcap and seekable runs use more, for the input threads' buffers (about 24 MB each, `--zstd-buffer-mb`).

**Correctness**
- **Output byte-identical to the original build** in every run above, and in 75 regression runs:
  - both feeds as pcap, `.zst`, seekable `.zst` (frames on record boundaries or not) and a file with records bigger than a frame
  - 0–8 indexers, 1–16 workers, forced rebalancing, batches down to 64 bytes
  - truncated, corrupt and pcapng inputs: same warnings and errors as before
  - the NASDAQ summary lines (messages, gaps, book sizes, checks) are identical too
- **Batch boundaries** from the input threads' record lists equal the reader's own walk, at batch sizes from 64 bytes to 16 MB.
- **Mutation checks:** shifting one record boundary in seven makes 6 synthetic cases fail; sending one message in 97 to the wrong shard makes 5 fail. So the tests reach both new paths.
- **ThreadSanitizer** found a use-after-free in the input threads. The reader could free a finished piece of input while its input thread was still returning from handing over the last chunk. It's fixed: pieces are freed only once their input thread is done with them. Since then, 32 runs and 56 repeated runs are clean.
- **A second race, found by reading the code** and fixed before release: when a whole batch is on another feed address, every worker falls back to the full parse. Worker 0 then rewrote a field that the other workers were still reading. The index now has its own copy.

