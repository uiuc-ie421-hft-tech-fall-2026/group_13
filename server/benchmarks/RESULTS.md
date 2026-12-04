# Multithreaded IEX parser: benchmark results and how to re-run them

**Author:** Evan Carl. Week 4, Nov 28 2026. Code: branch `evan/week4-fullday`.
**For:** Xinning's benchmark report. Every number below can be re-run with the commands in the "How to re-run" section.

**The parsers compared:**
- `iex_parser`: the original single-threaded parser, `-O2`. It's the baseline.
- `iex_parser_mt`: the new multithreaded parser. **Its output is byte-identical to `iex_parser`'s**; that was checked on every capture below, including the full day.

## Headline results
| Capture | Symbols | Platform | `iex_parser` | `iex_parser_mt` | Speedup |
|---|---|---|---|---|---|
| **Full day** 2026-11-03 (41.3 GB, 303M packets) | all (359.6M rows, 35.5 GB CSV) | Windows | 432.3 s | **33.6 s** (16 threads); 40.1 s (default, 8) | **12.9×** (10.8×) |
| | | Linux | 260.2 s | **40.6 s** (8 threads) | **6.4×** |
| | 5 (`sym.txt`, 3.6M rows) | Windows | 311.0 s | **13.9 s** (2 threads) | **22.4×** |
| | | Linux | 190.0 s | **18.3 s** (2 threads) | **10.4×** |
| **1 GB slice** 10:00–10:05 ET (7.34M packets) | all | Windows | 11.73 s | **0.381 s** (6 threads) | **30.8×** |
| | | Linux | 7.52 s | **0.383 s** (8 threads, `mmap`) | **19.6×** |
| | 5 (`sym.txt`) | Windows | 7.99 s | **0.293 s** (1 thread) | **27.3×** |
| | | Linux | 4.17 s | **0.139 s** (2 threads, `mmap`) | **30.0×** |

**What limits it**

**Full day: the disk.** The 41 GB file is bigger than RAM, so every run reads it from the SSD.
- **5 symbols:** the MT parser takes as long as simply reading the file (14.2 s on Windows, 18.1 s on Linux), so the parser adds essentially no time. More threads change nothing.
- **All symbols:** the run also writes 35.5 GB of CSV to the same SSD, about 77 GB of disk traffic in 34–41 s.
  - The reader thread is busy for the whole run, while the workers sit idle 79–81% of the time.
  - So a second writer thread wouldn't help: the disk is the limit, not the code.

**1 GB slice: one thread of the pipeline.** The file sits in memory after the first run. Speed levels off at 4–8 worker threads: the single reader is the limit on Windows, the single writer on Linux.

**Why the Linux speedups look smaller:** the *original* parser runs much faster on Linux (260 s vs 432 s for the full day), while `iex_parser_mt` takes about the same time on both.

## Full-day details
**Windows**
- 3 runs per MT configuration, median shown.
- The original parser was run once per mode; each run takes 5–7 minutes.
- Raw data: [`bench_fullday_windows.csv`](bench_fullday_windows.csv).

Throughput is input size ÷ wall time (41,313 MB). Speedup is relative to `iex_parser` on the same symbol set.

| Workers | All symbols: time | MB/s | Speedup | Peak memory | 5 symbols: time | MB/s | Speedup | Peak memory |
|---|---|---|---|---|---|---|---|---|
| `iex_parser` | 432.3 s | 96 | 1.0× | 1,597 MB | 311.0 s | 133 | 1.0× | 32 MB |
| 1 | 62.3 s | 663 | 6.9× | 84 MB | 14.1 s | 2,927 | 22.0× | 36 MB |
| 2 | 41.4 s | 998 | 10.4× | 110 MB | **13.9 s** | **2,969** | **22.4×** | 46 MB |
| 4 | 34.1 s | 1,213 | 12.7× | 156 MB | 14.0 s | 2,957 | 22.3× | 63 MB |
| 8 (default) | 40.1 s ¹ | 1,031 | 10.8× | 231 MB | 15.2 s ¹ | 2,727 | 20.5× | 98 MB |
| 16 | **33.6 s** | **1,228** | **12.9×** | 387 MB | 14.1 s | 2,922 | 22.0× | 168 MB |
| 8, `--batch-bytes 16777216` | 38.7 s | 1,067 | 11.2× | 744 MB | 18.2 s | 2,275 | 17.1× | 367 MB |
| 8, `--io mmap` (2 runs, mean) | 60.9 s | 678 | 7.1× | 21 GB ² | 37.3 s | 1,106 | 8.3× | 21 GB ² |
| Plain file read (`measure_disk_read.ps1`) | 14.2 s | 2,908 | | | | | | |

¹ The 8-thread runs went first, straight after the 7-minute original-parser run, and had the widest spread (10–15%). The 4- and 16-thread figures are probably the fairer measure of the plateau.
² With `mmap`, mapped file pages count as the process's memory. They are the OS's file cache, not memory the parser allocates.

**Linux** (Docker on WSL2, same laptop; 15 GB of RAM visible to Linux, so the file is read from disk)
- MT: 3 runs per configuration, median shown. The original parser was timed once per mode.
- Raw data: [`bench_fullday_linux.csv`](bench_fullday_linux.csv).

| Configuration | All symbols: time | MB/s | Speedup | 5 symbols: time | MB/s | Speedup |
|---|---|---|---|---|---|---|
| `iex_parser` (1 run) | 260.2 s | 159 | 1.0× | 190.0 s | 217 | 1.0× |
| MT, `read()` (default), 1 thread | | | | 19.3 s | 2,136 | 9.8× |
| MT, `read()`, 2 threads | | | | **18.3 s** | **2,264** | **10.4×** |
| MT, `read()`, 8 threads | **40.6 s** (peak 243 MB) | **1,016** | **6.4×** | 18.8 s (peak 94 MB) | 2,201 | 10.1× |
| MT, `mmap`, 1 / 2 / 4 / 8 / 16 threads | 95.4 / 96.0 / 97.4 / 97.7 / 100.1 s | 433 → 413 | 2.7× → 2.6× | | | |
| Plain file read (`dd`) | 18.1 s | 2,281 | | | | |

The Linux sweep was cut short on purpose: the `mmap` runs were plainly limited by the reader, so the 5-symbol `read()` runs at 4 and 16 threads were skipped. The thread counts the plan asks for (1, 2, 4, 8) are all covered on Windows, the same machine as the week 1 baseline.

**`mmap` is 2.4× slower than `read()` on the full day.** With `mmap`, the single reader thread takes every page fault from disk one after another (about 430 MB/s), so adding threads changes nothing. **So `--io auto` now uses `read()` on every platform.** `mmap` only wins when the file is already in memory (the 1 GB slice on Linux: 0.139 vs 0.184 s).

## 1 GB slice details
- Every thread count, the `mt-native`/`pgo` builds and pinning are in [`../parsers/IEX/THREADING_DESIGN.md`](../parsers/IEX/THREADING_DESIGN.md), under "Current results".
- Raw data: [`bench_windows.csv`](bench_windows.csv) and [`bench_linux.csv`](bench_linux.csv).
- Those Linux runs used `--io mmap`, which was the Linux default then. The file fits in memory there, so that was the fast option.

## Correctness checks behind these numbers
- **Full day, both platforms:** `iex_parser` and `iex_parser_mt` (8 threads) produce **byte-identical** CSVs, for all symbols and for `sym.txt`.
- **Full day, Windows:** `validate_output.py` passes on the all-symbol output: 359.6M rows, 0 errors. The only 12 warnings are a real BH.A order at $214,748.36.
- IEX sequence gaps: 0. IEX messages: 360,812,837.
- **The team's tools:** on the full-day AAPL output, Xinning's order-book validation and replay reports come out identical to her committed ones (`server/tests/integration_check.sh`).

## Machine
- **Laptop:** Intel Core Ultra 7 155H (16 cores / 22 threads: 6 P-cores, 8 E-cores, 2 low-power E-cores), 31.5 GB RAM, KIOXIA 2 TB NVMe, Windows 11, **on AC power**.
- **Windows build:** MSYS2 UCRT64 g++ 13.2.
- **Linux:** Docker Desktop gcc:13 (13.5) on WSL2 kernel 6.6, with the input on the Linux VM's ext4 disk.

## How to re-run

**Inputs.** Captures aren't in the repo. Make them from the IEX DEEP download (SETUP_NOTES §4):
```
editcap -F pcap 20261103_IEXTP1_DEEP1.0.pcap 20261103_DEEP_full.pcap                               # pcapng -> pcap (41.3 GB)
editcap -F pcap -A "2026-11-03 09:00:00" -B "2026-11-03 09:30:00" 20261103_DEEP_full.pcap window.pcap  # LOCAL time (US Central)
editcap -F pcap -r window.pcap slice_1gb.pcap 1-7340000
```

**Build** (from `server/parsers/IEX/src`): `mingw32-make release mt` on Windows (MSYS2 UCRT64 on PATH), `make release mt` on Linux.

**Windows** (PowerShell, from `server\benchmarks`). Each command appends one row per run to the CSV and prints the median.
```powershell
$S = "C:\path\to\20261103_DEEP_full.pcap"; $src = "..\parsers\IEX\src"
.\measure_disk_read.ps1 -Path $S -Runs 1
.\run_baseline.ps1 -Exe "$src\iex_parser.exe"    -Build O2    -InputPcap $S -Symbols ALL -Packets 303317033 -Runs 1 -Csv .\my_runs.csv
.\run_baseline.ps1 -Exe "$src\iex_parser_mt.exe" -Build MT-O2 -InputPcap $S -Symbols ALL -Packets 303317033 -Runs 3 -Csv .\my_runs.csv -ExtraArgs "--threads 8"
# 5 symbols: -Symbols ..\parsers\IEX\sym.txt     other thread counts: -ExtraArgs "--threads 16"
# 1 GB slice: -InputPcap <slice_1gb.pcap> -Packets 7340000 -Runs 5 -Warmup
```

**Linux** (bash, from the repo root):
```bash
S=/path/to/20261103_DEEP_full.pcap; B=server/parsers/IEX/src
dd if=$S of=/dev/null bs=8M                                   # read ceiling
bash server/benchmarks/run_bench.sh -e $B/iex_parser.out    -i $S -s ALL -r 1 -c my_runs.csv
bash server/benchmarks/run_bench.sh -e $B/iex_parser_mt.out -i $S -s ALL -r 3 -c my_runs.csv -a "--threads 8"
# 5 symbols: -s server/parsers/IEX/sym.txt     cold cache (needs root): add -C     1 GB slice: add -w, -r 5
```
**From Windows through Docker** (Linux numbers like the ones above): copy the capture into a Docker volume first, because a Windows folder mounted into Docker is much slower:
```powershell
docker volume create iexdata
docker run --rm -v iexdata:/vol -v C:\path\to\captures:/src:ro gcc:13 cp /src/20261103_DEEP_full.pcap /vol/
docker run --rm -v ${PWD}:/work -v iexdata:/data gcc:13 bash -c "cd /work/server/parsers/IEX/src && make release mt && cd /work && bash server/benchmarks/run_bench.sh -e server/parsers/IEX/src/iex_parser_mt.out -i /data/20261103_DEEP_full.pcap -s ALL -r 3 -a '--threads 8'"
```

**Correctness:**
- Compare outputs with `compare_outputs.ps1 -A <prefixA> -B <prefixB>` (Windows) or `cmp` (Linux).
- Run `python server/tests/validate_output.py <prefix>` on any output.
- For the team's tools, run `bash server/tests/integration_check.sh <full-day pcap>`.

**Expect variance:**
- 3–15% between runs.
- More on battery power: the laptop was 2× slower on battery.
- More while the laptop is charging from low.
