# CME and NASDAQ parsers: correctness checks and speed

Parsers: [`CME/PARSER.md`](CME/PARSER.md) (`cme_parser_mt`) and [`NASDAQ_ITCH/PARSER.md`](NASDAQ_ITCH/PARSER.md) (`nasdaq_parser_mt`). Both write the IEX parser's CSV format.

## Data
| Feed | Capture | Size | Contents |
|---|---|---|---|
| CME Globex MDP 3.0 | `dc3-glbx-a-20250214T041000.pcap` (2025-02-13 22:10–22:20 CT, feed A) | 1.0 GB, 1.55M packets | 2.18M SBE messages: 1.68M MDP 3.0 (book 46, order book 47, trades 48, ...), 0.50M from two other CME schemas |
| NASDAQ TotalView-ITCH 5.0 | `ny4-xnas-tvitch-a-20250304T*.pcap.zst`, 103 ten-minute files | 28.4 GiB compressed, 103 GiB as pcap | The March 4, 2025 session from its start (08:00 UTC, 3 AM ET) to 23:59 UTC, plus the last hour of the March 3 session (00:00–01:10 UTC) |

## Correctness
**Both parsers:**
- **Synthetic test:** `server/tests/test_cme_nasdaq_parsers.py` passes 21/21 on Windows and on Linux (gcc 13). Every expected row is written out by hand.
- **ThreadSanitizer:** no warnings, on the synthetic test and on real data.
  - NASDAQ: 9 `.zst` files, 3 decompressor threads, 392 batches.
  - CME: the full 1 GB capture.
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

On battery, the `sym.txt` default run took 190.6 s.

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
- **From 8 workers on, the single reader thread is the limit.** It cuts the input into batches, at about 1 GB/s while the run writes 10 GB of output. More workers then add only memory.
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

- **The instrument-definition first pass takes 0.18 s** (it reads the file once more). Skip it with `--no-def-scan` when `--secdef` supplies the names, or when SecurityIDs are enough.
- **8 workers, without the first pass:** 2.2 GB/s.
- **From 8 workers on, the reader is the limit,** as with IEX. It cuts batches and counts messages, at about 0.35 s of work per GB.
