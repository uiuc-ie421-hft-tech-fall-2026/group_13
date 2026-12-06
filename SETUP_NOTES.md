# SETUP_NOTES

How to build and run the **IEX DEEP parser** (`server/parsers/IEX/src/iex_parser.cpp`) **without the Vagrant VM**, plus every problem hit along the way.

Written by Evan Carl (Group 13), week 1, Nov 11 2026. Tested on Windows 11 with MSYS2 UCRT64 g++ 13.2.0. The same Makefile works on Linux and in the Vagrant VM with `make`.

Benchmark numbers are in [`server/benchmarks/BASELINE.md`](server/benchmarks/BASELINE.md).

---

## 1. Dependencies

| What | Needed for | Notes |
|---|---|---|
| g++ with C++17 (tested: MSYS2 UCRT64 g++ 13.2.0) | building the parser | **The parser uses only the C++ standard library.** No Boost, no libpcap, no OneTick headers. |
| `mingw32-make` (Windows) or `make` (Linux) | the Makefile | Ships with the MSYS2 UCRT64 toolchain: `pacman -S mingw-w64-ucrt-x86_64-make` |
| `gprof` | profiling (optional) | Ships with binutils in MSYS2 and Linux |
| Wireshark CLI tools: `editcap`, `capinfos` | converting pcapng to pcap, slicing captures, counting packets | Windows: `winget install --id WiresharkFoundation.Wireshark -e` (installs to `C:\Program Files\Wireshark`). Linux: `apt install wireshark-common`, or use `tcpdump` as the original pipeline did. |
| OneTick, Strategy Studio | loading and backtesting | **Not needed to build or run the parser.** Linux-only; see the Vagrant docs in `server/readme.md` and `strategystudio/README.md`. |

## 2. Build (Windows / MSYS2)

```powershell
$env:PATH = "C:\msys64\ucrt64\bin;$env:PATH"   # g++, mingw32-make AND the runtime DLLs
cd server\parsers\IEX\src
mingw32-make release          # -> iex_parser.exe  (-O2, the official build)
mingw32-make all              # also iex_parser_o0.exe, iex_parser_prof.exe, iex_parser_split.exe
mingw32-make clean
```
On Linux or in the VM, run `make release` instead. The binaries are named `iex_parser.out` etc., as before.

Makefile targets:

| Target | Flags | Purpose |
|---|---|---|
| `release` | `-O2` | Official build and baseline |
| `debug-o0` | (no `-O`) | Same flags as the original Vagrantfile build |
| `profile` | `-O2 -g -pg` | For gprof |
| `split` | `-O2` | `iex_parser_split.cpp`, which writes 26 files per type split by the symbol's first letter |

## 3. Run

```powershell
iex_parser.exe <input.pcap> <output_prefix> <ALL | symbols.txt>
```
- **Output:** `<output_prefix>_trd.csv` (trades), `<output_prefix>_prl.csv` (price level updates), and `<output_prefix>.txt` (a list of the two CSVs, read by OneTick's `ascii_loader`).
- **Symbols:** `ALL` keeps every symbol. `server/parsers/IEX/sym.txt` keeps AAPL, MSFT, NVDA, META and GOOGL, which is what the original pipeline used.
- **Messages decoded:** IEX DEEP (IEX-TP v1) types `T` (trade report), `8` (price level update, buy side) and `5` (price level update, sell side). Every other message type is skipped.

## 4. Getting a capture the parser can read

**The parser only reads classic libpcap files with microsecond timestamps.** It skips a 24-byte global header and then expects 16-byte record headers. IEX distributes DEEP captures as **pcapng**, even when the file is named `.pcap`. Check the first four bytes:
- `0a 0d 0d 0a` means pcapng and **must be converted**.
- `d4 c3 b2 a1` means classic pcap (microsecond), which is fine.

The original pipeline (`download_and_parse.py`) converted with `tcpdump -r - -w -`. On Windows, use `editcap` instead:
```powershell
$ws = "C:\Program Files\Wireshark"
& "$ws\capinfos.exe" -M input.pcap                       # type, packet count, link type (must be Ethernet)
& "$ws\editcap.exe" -F pcap input.pcap full.pcap          # pcapng -> classic microsecond pcap
& "$ws\editcap.exe" -F pcap -A "2026-11-03 09:00:00" -B "2026-11-03 09:30:00" full.pcap window.pcap   # time window (LOCAL time)
& "$ws\editcap.exe" -F pcap -r window.pcap slice.pcap 1-10000    # first 10k packets
```
- **Always pass `-F pcap` to *every* editcap command.** editcap writes **pcapng by default**, even when the input is classic pcap. Leave it off and the parser crashes with `Invalid parser state; the length of UDP packet payload should be forty plus the payload_len within IEX header`.
- `editcap -A/-B` and `capinfos` show **local machine time**, not exchange time. On a US Central machine, 08:30 is the 9:30 ET open.
- Keep captures **outside the repo**. `.gitignore` blocks `*.pcap*` as a safety net.

## 5. Compile/runtime errors hit, and fixes (all on branch `evan/week1-build-baseline`)

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 1 | `fatal error: /vagrant/utils/logger.h: No such file or directory` (in `iex_parser.cpp`, `iex_parser_split.cpp` and `decode_messages.cpp`, line 12) | Absolute include path that only exists inside the Vagrant VM | Changed to `#include "../../../utils/logger.h"`. This still resolves to `/vagrant/utils` inside the VM. |
| 2 | At runtime: `Unable to open file` on stderr, log lost | `server/utils/logger.cpp` hardcoded `/vagrant/logfile.log` | Now uses `$LOG_FILE_PATH` (the same variable `logger.py` and `server/.env` use), falling back to `./logfile.log` |
| 3 | Output CSVs on Windows have `\r\n` line endings, so they don't byte-match Linux output | Output `ofstream`s were opened in text mode | Added `ios::binary` to the output `open()` calls in `iex_parser.cpp` and `iex_parser_split.cpp`. No change on Linux. |
| 4 | Exe exits instantly with code `-1073741515` (`0xC0000135`, DLL not found) | MinGW binaries need `libstdc++-6.dll`, `libgcc_s_seh-1.dll` and `libwinpthread-1.dll` | Put `C:\msys64\ucrt64\bin` on PATH. `server/benchmarks/run_baseline.ps1` does this itself. |
| 5 | Compiler warnings: `-Wsign-compare` at `iex_parser.cpp:247`, unused `message_id` at lines 260 and 290 | Pre-existing in the original code | Left as-is on purpose, so the baselined code is unchanged. Harmless. |
| 6 | `gprof` on Windows prints an **empty** flat profile and call graph | MinGW-w64's gprof can't map samples when the exe uses ASLR (dynamic base / high-entropy VA, on by default in recent binutils). Time inside the libstdc++ DLL is also never attributed. | The `profile` target now links with `-static -no-pie -Wl,--disable-dynamicbase,--disable-high-entropy-va` on Windows. Even so, gprof on Windows under-samples (≈2 s of samples for ≈10 s of CPU), so use its *ranking* and *call counts*, not its absolute seconds. |
| 7 | Parser crashed: `Invalid parser state; the length of UDP packet payload should be forty plus the payload_len...` | The input was pcapng, because `editcap` writes pcapng unless given `-F pcap` | Re-cut with `editcap -F pcap ...` (section 4) |
| 8 | No build system | Only a `g++` line in `server/Vagrantfile` (no `-O`, so unoptimized) | Added `server/parsers/IEX/src/Makefile` |
| 9 | `mingw32-make clean` from plain PowerShell: `CreateProcess(NULL, rm -f ...) failed` | No `rm` unless MSYS2 or Git `usr/bin` is on PATH | The Makefile uses `rm -f` when it exists and falls back to `del /Q` otherwise |

## 6. Environment variables (`server/.env`)

`server/.env` is only read by the Python and shell pipeline scripts. **The C++ parser reads only `LOG_FILE_PATH`, and that one is optional.** Every value in `.env` is a `/vagrant/...` path, so outside the VM all of them are wrong. When you run the scripts outside the VM, override the ones they use:

| Variable | Used by | Outside the VM |
|---|---|---|
| `LOG_FILE_PATH` | `logger.cpp`, `logger.py` | Optional; defaults to `./logfile.log` |
| `IEX_PARSER`, `IEX_PARSER_SPLIT` | `download_and_parse.py` | Point at the built `.exe` |
| `ONE_TICK_PARSED` | `download_and_parse.py` | The output folder |
| `UTILS_DIR_PATH` | `download_and_parse.py`, `load.py` (`sys.path`) | `server` (the folder containing `utils/`) |
| `IEX_DOWNLOADS`, `DOWNLOAD`, `DOWNLOAD_AND_PARSE` | the download scripts | Only if downloading from IEX |
| `INSTALL_DIR`, `ASCII_LOADER`, `ONE_TICK_CONFIG`, `FORMAT_FILE`, `LOAD` | `load.py` (OneTick) | OneTick only, so they need the Linux VM |
| `BASH_PATH`, `BASH_LOGGER` | shell scripts | Linux only |

## 7. Linux-only pieces (out of scope for week 1)

- **`download_and_parse.py`** pipes `gunzip | tcpdump | iex_parser.out /dev/stdin`. `tcpdump` and `/dev/stdin` don't exist on Windows. Use `editcap` (section 4) and pass a file path instead.
- **`server/parsers/IEX/download_parse_load.sh`** has a broken shebang (`#!/vagrant/.env BASH_PATH`). Run it as `bash download_parse_load.sh`.
- **OneTick** (`ascii_loader_daily.exe` and the server) and **Strategy Studio** are Linux x86_64 only and need the Vagrant VMs or a Linux box.
- **`client/OMD/.../one_tick_config.txt`** hardcodes `/home/vagrant/oneTickClient/OMD`.

## 8. Known parser quirks (documented, *not* fixed unless marked, so the baseline stays the original code)

- **✅ FIXED (Nov 28): header/data column mismatch, which broke OneTick loading** (KNOWN_ISSUES E1).
  - **The bug:** both CSV headers include `Message ID`, but the data rows never contained it. `message_id` was computed and never written, hence the "unused variable" warning. Trade rows had 9 fields under a 10-column header, and price-level rows 10 under an 11-column header. `server/dataloaders/format.cfg` has `symbol_index=5`, but the symbol sat at index **4**, so OneTick would key on Size/Price. The older `dataloaders/example_data/*.csv` *do* contain Message ID, so this was a regression.
  - **The fix:** `iex_parser`, `iex_parser_split` and `iex_parser_mt` all write `Message ID` after `Send Time` again: the 1-based running count of IEX messages in the file, all types, the same values as the 2023 example data. Every row now has the header's field count, and `symbol_index=5` is correct with no change to `format.cfg`. The counter is now 64-bit; `int` overflowed past 2^31 messages.
  - **Note:** the ID counts messages *within one input file*. Two files from the same day (for example two time-window slices) both start at 1. If OneTick needs IDs unique across a whole day, parse the whole day as one file, or switch to IEX's own message sequence number.
- **Capture clock is about 37 s ahead of IEX send time** in the Nov 3 2026 capture. This matches the TAI–UTC offset, so the capture host was probably on TAI. Confirm with the data source before relying on "Packet Capture Time".
- **Output buffered in memory:** output rows are kept in a `std::string` and only written every 10M packets ([iex_parser.cpp:156-167](server/parsers/IEX/src/iex_parser.cpp)), so peak memory grows with output volume.
- **Timestamp precision lost:** capture time is computed as a `double` ([line 209](server/parsers/IEX/src/iex_parser.cpp)), which loses nanosecond precision. The nanosecond value at line 210 is built from microseconds anyway.
- **Length check in the wrong place:** the `incl_len < 42` check (line 217) runs *after* 42 bytes have already been skipped. On a short packet the stream gets out of sync.
- **Fixed headers assumed:** Ethernet + IPv4 with no options + UDP (42 bytes). There is no VLAN tag handling and the link type isn't checked.
- **Coarse built-in timer:** it uses `time()` (1 s resolution). Use `server/benchmarks/run_baseline.ps1` for real timing.
- **`exit(0)` inside `parse()`,** so destructors and cleanup after the parse loop never run.
- **Per-packet copies:** a fresh `std::vector` is allocated for every packet and message (lines 222, 236, 252, 268). See the profile in BASELINE.md.

## 9. Multithreaded parser `iex_parser_mt` (week 2, branch `evan/week2-mt-parser`)

Design and results: [`server/parsers/IEX/THREADING_DESIGN.md`](server/parsers/IEX/THREADING_DESIGN.md).

```powershell
$env:PATH = "C:\msys64\ucrt64\bin;$env:PATH"
cd server\parsers\IEX\src
mingw32-make mt                     # -> iex_parser_mt.exe   (Linux/VM: make mt -> iex_parser_mt.out)
mingw32-make mt-native              # -O3 -march=native -flto: tuned to THIS machine's CPU
mingw32-make pgo PGO_TRAIN=C:/MyData/Claude/market_data_11_3_26/converted/slice_1gb.pcap   # + profile-guided
iex_parser_mt.exe <input.pcap> <output_prefix> <ALL | symbols.txt> [--threads N] [--batch-bytes B] [--pool P] [--io auto|mmap|read] [--cpus LIST] [--orig-decode]
```

- **Same positional arguments, same output files, byte-identical output** to `iex_parser.exe`.
- **`--threads N`:** decode worker threads. The default is `min(8, hardware threads)`, where throughput peaked. There is also one reader thread and one writer thread.
- **`--batch-bytes B`:** input bytes per batch (default 4 MiB). Tiny values (e.g. `64`) are only for testing the reorder logic.
- **`--pool P`:** batch buffers in flight (default `2N+4`). This caps memory at about P × (batch + its output).
- **`--orig-decode`:** formats rows with the original `decode_messages.cpp` functions. The output is the same, but it doesn't scale (see below). It's kept for comparison only.
- **What it prints at the end:**
  - packets, IEX messages, rows and IEX sequence gaps
  - wall time and MB/s
  - per thread, busy vs. queue-wait seconds
- **Unlike the baseline, it rejects bad input up front:**
  - pcapng
  - nanosecond pcap
  - a link type other than Ethernet
  - a truncated final record, which it drops with a warning
- **It exits 1 with a message on a corrupt packet,** where the baseline aborts with `terminate`.
- **Equivalence check:** `server\benchmarks\compare_outputs.ps1 -A <prefixA> -B <prefixB> [-IncludeIndex]`. It compares SHA-256 hashes and shows the first differing line. It exits 0 when the outputs are identical.
- **`--io`:** `auto` (the default) uses `read()` on every platform. `--io mmap` only helps when the file is already in the page cache. On the full 41 GB day it was 2.4× slower on Linux and 1.5× slower on Windows (`server/benchmarks/RESULTS.md`).
- **`--cpus LIST`:** pins the reader, the writer, then the workers to the listed CPUs, for example `--cpus 2-11`.
- **The summary also prints `Peak RSS`.** With `mmap`, that figure includes the mapped file's pages.
- **Benchmarks:**
  - Windows: `run_baseline.ps1 ... -ExtraArgs "--threads 8" -Csv .\mt_prototype.csv`.
  - Linux: `bash server/benchmarks/run_bench.sh -e <exe> -i <pcap> -a "--threads 8" [-C for cold cache]`.
- **Running on the target Linux box:** [`server/parsers/IEX/LINUX_BOX_RUNBOOK.md`](server/parsers/IEX/LINUX_BOX_RUNBOOK.md).
- **ThreadSanitizer:** **Linux only.** Neither MinGW gcc nor clang supports `-fsanitize=thread` on Windows. From Windows, use Docker Desktop:
  ```powershell
  docker pull gcc:13          # once, about 2 GB
  docker run --rm --security-opt seccomp=unconfined `
    -v C:\MyData\Claude\group_02_project-fork:/work `
    -v C:\MyData\Claude\market_data_11_3_26\converted:/data:ro `
    gcc:13 bash /work/server/tests/run_tsan.sh /data/slice_10k.pcap
  ```
  It prints `TSan: 19/19 runs clean` and exits 0 when no races are found. On Linux or in the VM, run `bash server/tests/run_tsan.sh <small.pcap>`.

**Tests** (week 3). Run them from the repo root after building:

| Command | What it checks | Needs |
|---|---|---|
| `python server/tests/test_iex_parsers.py` | Every built parser, and every MT mode, against a synthetic IEX pcap with an independently computed expected CSV: Message IDs, prices up to the 4-byte limit, sale conditions, flags, symbol filter (including a CRLF file) | Nothing but the build |
| `python server/tests/validate_output.py <prefix> [--expect-trd N --expect-prl N]` | Any parser output: headers, field counts, Message IDs unique and increasing across both files, capture time never backwards, field values; a negative price is an error. Streams, so full-day output works. | The output CSVs |
| `bash server/tests/integration_check.sh <full-day.pcap>` | AAPL full day through Asher's `csv_to_text_tick.py` and Xinning's order-book validator, replay and unit tests. Her committed reports must come out identical. | The full-day capture; `git fetch` for the teammates' branches |
| `bash server/tests/run_tsan.sh <small.pcap>` | Data races (ThreadSanitizer) | Linux or Docker (see above) |

Problems hit in week 2:

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 10 | With the original decode functions, **more threads made parsing slower** (on battery, 16 threads: 82 s vs 11.5 s for 1 thread on the 1 GB slice; on AC, 8 threads: 28.2 s vs 7.0 s), while queue wait stayed under 0.1% | Workers serialised on C runtime locks in the decode path. Most likely: `std::to_string(double)` on MinGW goes through `vsnprintf` → `__pformat` → `__gdtoa`, whose big-integer allocator takes a **process-wide lock**. Each message also made several short-lived heap strings, which contend on the heap lock. | The MT parser formats with `std::to_chars` (lock-free, no allocation) directly into per-batch buffers, and checks the symbol filter *before* formatting. The output is still byte-identical, verified by hash. `--orig-decode` keeps the old path for comparison. |
| 11 | In a PowerShell test loop, `& exe ... @extra` printed the usage text | `$extra = if (...) { @("--orig-decode") } else { @() }`: a PowerShell `if` expression unrolls a one-element array into a plain string, and splatting a string doesn't pass it as one argument | Force an array, `$extra = @(if (...) { "--orig-decode" })`, or pass the flag literally. This was a test-script bug only; the parser was fine. |
| 12 | TSan build aborts at startup in most runs: `FATAL: ThreadSanitizer: unexpected memory mapping` | gcc 13's TSan can't cope with the high mmap address randomization of 6.6+ kernels (WSL2 uses 6.6) | Run the binary under `setarch $(uname -m) -R` (ASLR off). In Docker this needs `--security-opt seccomp=unconfined`, or `setarch` fails with "Operation not permitted". `run_tsan.sh` does both. |
| 13 | On Linux, a run with `sym.txt` writes **no rows**, silently | git's `core.autocrlf=true` checks `sym.txt` out with CRLF. Windows text-mode streams strip the `\r`; Linux keeps it, so the symbols become `"AAPL\r"`. This affects the original `iex_parser` too, including in the Vagrant VM, which shares the Windows folder. | `iex_parser_mt` strips a trailing `\r`. Proper fix: `.gitattributes` with `*.txt text eol=lf`, plus the same strip in `iex_parser.cpp`. |

## 10. CME and NASDAQ parsers (branch `evan/cme-nasdaq-parsers`)

Two new multithreaded parsers. They write the same `_trd.csv` / `_prl.csv` / `.txt` files as `iex_parser_mt`, with the same leading columns, so the team's tools read them unchanged. The column guides and designs are in [`server/parsers/CME/PARSER.md`](server/parsers/CME/PARSER.md) and [`server/parsers/NASDAQ_ITCH/PARSER.md`](server/parsers/NASDAQ_ITCH/PARSER.md). Speeds are in [`server/parsers/MULTI_EXCHANGE_RESULTS.md`](server/parsers/MULTI_EXCHANGE_RESULTS.md).

```powershell
$env:PATH = "C:\msys64\ucrt64\bin;$env:PATH"
cd server\parsers\CME\src;         mingw32-make     # -> cme_parser_mt.exe    (Linux: make -> .out)
cd ..\..\NASDAQ_ITCH\src;           mingw32-make     # -> nasdaq_parser_mt.exe
nasdaq_parser_mt.exe <dir | file | @list.txt> <output_prefix> <ALL | symbols.txt> [--threads N] [--zstd-threads K] ...
cme_parser_mt.exe    <dir | file | @list.txt> <output_prefix> <ALL | symbols.txt> [--threads N] [--secdef secdef.dat] ...
```

- **Input:**
  - Both parsers read `.pcap` and `.pcap.zst` (zstd-compressed) files, in microsecond or nanosecond pcap, with or without VLAN tags.
  - The input can be one file, a directory (read in name order) or `@list.txt`.
  - zstd support needs libzstd at build time: MSYS2 package `mingw-w64-ucrt-x86_64-zstd`, Debian `libzstd-dev`. The Makefile detects it.
- **NASDAQ:**
  - It rebuilds every order book, so start at the session's first file: `...T080000.pcap.zst` for March 4, 2025.
  - Its "unknown order refs" count must be 0 when you do.
  - To leave out the March 3 tail, use a list file. For example, in bash: `ls .../20250304/*.zst | awk -F/ '$NF >= "ny4-xnas-tvitch-a-20250304T080000"' > day.lst`, then run with `@day.lst`.
- **CME:**
  - Prices are Globex prices as sent. Multiply by the instrument's DisplayFactor for conventional prices.
  - The capture has no instrument-definition channel, so most symbols come out as SecurityIDs. Pass CME's `secdef.dat` with `--secdef` for names.
- **Speed:** with `.zst` input, decompression is the limit. `--zstd-buffer-mb 2048` lets the next files decompress in parallel: the full NASDAQ day with `sym.txt` drops from 110 s to 53 s, at about 9 GB of memory. The default is 24 MB.
- **Shared code:** [`server/parsers/common/mt_common.h`](server/parsers/common/mt_common.h) holds the queues, the pcap/zstd input and the UDP header walk. The IEX parser keeps its own copy, so its output and timings don't change.

| Command | What it checks | Needs |
|---|---|---|
| `python server/tests/test_cme_nasdaq_parsers.py` | Both parsers against synthetic captures, every row written out by hand, at 1–8 threads and tiny batches. Covers all ITCH order and trade types, sessions, gaps, stray packets, VLAN/no VLAN, µs/ns pcap, multi-file input, CME book/trade/reset/implied/null fields, definitions, `--secdef`, symbol filters | Nothing but the build |
| `python server/tests/ref_nasdaq_decoder.py <in> <prefix> <ALL\|syms>` then `cmp` | A slow, independent Python decoder. The parser's CSVs must match it byte for byte | A plain `.pcap` capture |
| `python server/tests/ref_cme_decoder.py <in> <prefix> <ALL\|syms>` then `cmp` | The same, for CME | A plain `.pcap` capture |

Problems hit:

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 14 | The parser hung at the start of a `.zst` run, using no CPU | Two bugs in the zstd reader. (1) After a frame ends, `ZSTD_decompressStream` returns a non-zero size hint for the next frame, which was taken as "file ends mid-frame", an error. (2) That error then hung shutdown: it waited for more chunks from a decompressor thread that had already stopped. | Track "mid-frame" only on calls that make progress. Shutdown now stops and closes the decompressor queues first. Truncated `.zst` files now exit 1 with a clear message. |
| 15 | A rebuild "succeeded" but the old binary kept running | `(cd A && make | grep -v g++) && (cd B && make ...)`: `grep -v` exits 1 when it prints nothing, so the second build never ran | Don't chain builds after a filtering `grep`; check the binary's timestamp. |
| 16 | The CME run reported 88 "malformed" packets and 86 "out-of-order" packets | DHCP broadcasts (port 67) and port-10004 traffic in the capture, read as MDP | A packet is MDP only if its whole message chain is valid, and only those packets enter the sequence check. All 55 MDP channels: 0 gaps, 0 out of order. |
| 17 | A session change exactly at a batch boundary was counted twice in the NASDAQ summary | The worker and the writer's cross-batch check both counted it | The worker counts only changes inside a batch. Found by the synthetic test with 64-byte batches. |
