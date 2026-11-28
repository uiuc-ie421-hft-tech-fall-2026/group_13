# IEX parser: single-threaded baseline

**This is the reference every later parser benchmark is compared against.** Raw per-run data is in [`baseline.csv`](baseline.csv). Re-run with [`run_baseline.ps1`](run_baseline.ps1).

- **Measured:** Wed Nov 11 2026, by Evan Carl (Group 13)
- **Code:** `server/parsers/IEX/src/iex_parser.cpp`, branch `evan/week1-build-baseline`, base commit `38c8ed3`. The parser logic is unchanged; only the portability fixes in `SETUP_NOTES.md` §5 are applied.

## Verdict
**The parser is CPU-bound on a single core.**
- It runs at 93–137 MB/s using 95–99% of one core.
- Simply reading the same file runs at about 7,000 MB/s (warm cache), and the parser kept the same speed on a 41 GB file larger than RAM, where reads come from disk.
- 88–91% of CPU time is user mode; kernel time (file reads) is under 1 s per GB.

So there is plenty of I/O headroom, and multithreading the decode work should give real speedup. The serial parts that will limit it are reading packets, merging in timestamp order, and writing output.

## Machine
| | |
|---|---|
| CPU | Intel Core Ultra 7 155H, 16 cores / 22 threads |
| RAM | 31.5 GB |
| Disk | KIOXIA KXG80ZNV2T04 2 TB NVMe SSD |
| OS | Windows 11 Home 10.0.26200 |
| Compiler | MSYS2 UCRT64 g++ 13.2.0 |

## Input
The source is `20261103_IEXTP1_DEEP1.0.pcap`, an IEX DEEP capture of Nov 3 2026: 303,317,033 packets in pcapng, 46.8 GB. It was converted with `editcap -F pcap` and kept outside the repo in `C:\MyData\Claude\market_data_11_3_26\converted\`.

| File | Packets | Bytes | Span (ET) | Used for |
|---|---|---|---|---|
| `slice_1gb.pcap` | 7,340,000 | 1,000,833,461 | 10:00:00–10:04:58 | Main baseline (repeated runs) |
| `20261103_DEEP_full.pcap` | 303,317,033 | 41,313,496,617 | 07:05–17:16 | Full-day reference (1 run) |

How the slice was made:
```
editcap -F pcap -A "2026-11-03 09:00:00" -B "2026-11-03 09:30:00" full.pcap window_0900_0930.pcap   # local time = US Central
editcap -F pcap -r window_0900_0930.pcap slice_1gb.pcap 1-7340000
```
- The slice contains **8,778,339 IEX messages** (exact, from gprof call counts): 110,672 trades, 8,644,433 price-level updates, and about 23k other types, which the parser skips.

## Commands
```powershell
cd server\parsers\IEX\src; mingw32-make release debug-o0
cd ..\..\..\benchmarks
.\measure_disk_read.ps1 -Path <slice_1gb.pcap> -Runs 4
.\run_baseline.ps1 -Exe ..\parsers\IEX\src\iex_parser.exe    -Build O2 -InputPcap <slice_1gb.pcap> -Symbols ALL                       -Packets 7340000 -Runs 3 -Warmup
.\run_baseline.ps1 -Exe ..\parsers\IEX\src\iex_parser.exe    -Build O2 -InputPcap <slice_1gb.pcap> -Symbols ..\parsers\IEX\sym.txt    -Packets 7340000 -Runs 3 -Warmup
.\run_baseline.ps1 -Exe ..\parsers\IEX\src\iex_parser_o0.exe -Build O0 -InputPcap <slice_1gb.pcap> -Symbols ALL                       -Packets 7340000 -Runs 3 -Warmup
.\run_baseline.ps1 -Exe ..\parsers\IEX\src\iex_parser_o0.exe -Build O0 -InputPcap <slice_1gb.pcap> -Symbols ..\parsers\IEX\sym.txt    -Packets 7340000 -Runs 3 -Warmup
```
Each configuration got one discarded warm-up run, then 3 measured runs, all with a warm OS file cache. The tables report the **median** run.

## Results: `slice_1gb.pcap` (1.00 GB, 7.34M packets)

| Build | Symbols | Wall (s) | CPU % | Peak mem (MB) | **MB/s** | Packets/s | IEX msgs decoded/s ¹ | Output rows/s ² | Output rows |
|---|---|---|---|---|---|---|---|---|---|
| **-O2 (baseline)** | **ALL** | **10.77** | 95.4 | 1,511 | **93.0** | 681,808 | 815,450 | 813,256 | 8,755,105 |
| **-O2 (baseline)** | **sym.txt** (5) | **7.70** | 97.6 | 12 | **130.0** | 953,427 | 1,140,190 | 7,796 | 60,016 |
| -O0 (original build) | ALL | 16.93 | 97.4 | 1,511 | 59.1 | 433,665 | 518,630 | 517,273 | 8,755,105 |
| -O0 (original build) | sym.txt (5) | 13.83 | 98.4 | 12 | 72.4 | 530,919 | 634,960 | 4,341 | 60,016 |

¹ The 8,778,339 messages in the slice ÷ wall time. Every message is decoded whatever the symbol filter, so this is the comparable "messages/s".
² Rows written to `_trd.csv` + `_prl.csv` ÷ wall time.

- **Run-to-run spread:** ≤ 3% for the three faster configurations, 5.8% for -O0 with sym.txt.
- **-O2 vs the original -O0 build:** 1.57× faster with ALL, 1.80× with sym.txt. Future speedups are quoted against **-O2**, so that compiler optimization isn't counted as threading speedup.

## Result: full day (41.3 GB, 303M packets), -O2 with sym.txt, single run

| Wall (s) | CPU % | Peak mem (MB) | MB/s | Packets/s | Output rows |
|---|---|---|---|---|---|
| 300.8 | 99.1 | 31 | 137.3 | 1,008,223 | 3,645,000 (126,770 trades + 3,518,230 PRL) |

- The file (41 GB) is bigger than RAM (31.5 GB), so most of it was read from disk. Throughput still matched the warm-cache slice, which confirms the parser is not I/O-bound.
- ALL on the full day was **not** run. It would write about 32 GB of CSV, and peak memory would be about 2 GB because output is flushed every 10M packets.

## I/O ceiling
`measure_disk_read.ps1` on `slice_1gb.pcap` (8 MB reads, no parsing):
- **6,117 MB/s** on the first run
- **7,018 MB/s** median on warm runs

That is about 75× (ALL) to 54× (sym.txt) faster than the parser.

CPU time split, from `UserProcessorTime` and `PrivilegedProcessorTime` on the release build:

| Symbols | Wall | User | Kernel |
|---|---|---|---|
| ALL | 10.71 s | 9.39 s | 0.92 s |
| sym.txt | 7.73 s | 7.03 s | 0.64 s |

## Profile (gprof, -O2, ALL, slice_1gb)
The full report is in [`profiles/gprof_O2_ALL_slice1gb.txt`](profiles/gprof_O2_ALL_slice1gb.txt).
- Built with `mingw32-make profile`, which is static and has ASLR off; see SETUP_NOTES §5 #6.
- gprof on Windows under-samples: about 2 s of samples for about 10 s of CPU. **Read the ranking and the call counts, not the absolute seconds.**

| Rank | % of samples | Function | What it is |
|---|---|---|---|
| 1 | ≈31 combined | `__gdtoa`, `__quorem_D2A`, `__pformat_*`, `__multadd_D2A`, `vsnprintf`, … | **`std::to_string(double)` for prices**: float-to-text conversion (listed first because it is the biggest group) |
| 2 | ≈21 combined | `string::_M_append`, `_M_mutate`, `_M_create`, `malloc`, `memcpy`, `new`/`delete` | String concatenation and growth; the per-packet and per-message `vector` copies |
| 3 | 15.4 | `parse_iex_message` (8,778,339 calls) | Per-message dispatch, `to_string` of timestamps, building the output line |
| 4 | 10.3 | `parse_price_level_update` | Decoding a PRL message into a string |
| 5 | ≈7 combined | `istream::read`, `filebuf::xsgetn`, `sentry` | Reading the pcap through `ifstream`, 16 + 42 + payload bytes per packet |
| — | 9.7 | `_mcount_private` | gprof's own instrumentation overhead |

**Key observations for week 2:**
1. **Most of the cost is formatting text, not decoding binary.** Every message is fully decoded *and* turned into strings, including `to_string(double)`, **before** the symbol filter runs (`iex_parser.cpp:298/313/326`). That's why sym.txt (5 symbols, 0.7% of rows) still costs 72% of the ALL run time.
2. **Copies on every packet and message:** a new `vector` per packet payload (line 222), another for the 40-byte header (236), the message block (252), and each message (268).
3. **The work is independent per message.** Decoding message N doesn't depend on message N−1, so it can run in parallel, as long as output order is restored (by packet capture time, then position in the packet).
4. **Keep single-threaded fixes separate from threading.** Moving the symbol filter before formatting, or removing the copies, would speed up the *single-threaded* parser on its own. If such fixes go in, re-baseline the single-threaded build first, so that "multithreading speedup" measures only threading.

## Known caveats in this baseline
- **msgs/s:** the parser doesn't count decoded messages itself. The 8,778,339 figure comes from gprof's exact call count of `parse_iex_message` on the slice.
- **Peak memory** is the Windows *working set* (resident memory), polled every 100 ms. The ALL figure (1.5 GB) is all the output held in a `std::string` until the end of the file, because the slice is under the 10M-packet flush point. String growth roughly doubles it compared with the 777 MB of output.
- **Output bug:** the CSV header has `Message ID` but data rows don't, so `format.cfg`'s `symbol_index=5` is wrong for this output. See SETUP_NOTES §8. It doesn't affect timing.
  - **Fixed Nov 28:** the column is now written, which makes the ALL output about 9% larger (about 8 more bytes per row).
  - The numbers above were measured *before* the fix. Re-baseline before comparing against new runs with ALL.
