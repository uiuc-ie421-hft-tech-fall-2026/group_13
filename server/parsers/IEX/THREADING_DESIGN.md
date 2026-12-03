# IEX parser: threading design

**Author:** Evan Carl (Group 13), week 2, Nov 16 2026
**Code:** [`src/iex_parser_mt.cpp`](src/iex_parser_mt.cpp), branch `evan/week2-mt-parser`
**Baseline it is measured against:** [`server/benchmarks/BASELINE.md`](../../benchmarks/BASELINE.md)

## Goal and contract
- **Parse a multi-GB IEX DEEP pcap using all cores.**
- **Output contract:** `<prefix>_trd.csv`, `<prefix>_prl.csv` and `<prefix>.txt` are **byte-identical** to the single-threaded `iex_parser`, with the same columns, formatting and row order (file order). So loaders and downstream tools need no changes, and correctness is checked with a hash.
- **Same command line,** plus optional `--threads N`, `--batch-bytes B` and `--pool P`.

### Message ID
- **The `Message ID` column is a running count:** the 1-based number of the IEX message within the file, counting every message type, as `iex_parser` computes it.
- **The problem for threads:** a worker only sees its own batch, so it can't know how many messages came before it.
- **The fix:** the reader, which already steps through every packet header, also adds up each packet's IEX `message_count` (the IEX header's offset 14, 72 bytes into the pcap record). It stamps each batch with the total so far (`first_msg_id`). A worker numbers its messages `first_msg_id + 1, + 2, …`.
- **No shared counter is involved,** and each worker checks that it decoded exactly as many messages as the reader counted.
- **Cost:** within measurement noise, about one extra 2-byte load per packet.

## Pipeline
```
               free_q  (recycled Batch*)
   ┌───────────────────────────────────────────────────────┐
   ▼                                                       │
[reader] ──work_q──▶ [worker 0..N-1] ──done_q──▶ [writer: reorder by seq → fwrite → recycle]
 fread 4 MiB,          decode + format into           writes batch k only after 0..k-1
 cut at record edge    the batch's own buffers
```
- **Reader (main thread):**
  - It checks the pcap magic and link type.
  - With `--io read`, it `fread`s about 4 MiB at a time and walks the 16-byte record headers to cut at the last complete record. The partial tail, less than one packet, carries over to the next batch.
  - With `--io mmap`, it walks the headers of the memory-mapped file, and a batch is just a range of the mapping. This is opt-in: `read()` is the default everywhere (see "Full-day results"). See "Linux target" below.
  - It numbers each batch (`seq`).
  - It never decodes.
- **Workers (N):** each one decodes a whole batch into **that batch's own** `trd`/`prl` strings. They walk the buffer with pointers, so nothing is copied per packet or per message.
- **Writer:** a reorder buffer indexed by `seq % pool`. It writes batches strictly in `seq` order, then returns them to `free_q`.

### Why this split, and not static file ranges per thread
- A pcap can only be split by walking its record headers. One reader does that at memory speed, which is cheap.
- A dynamic queue **load-balances across the hybrid P- and E-cores** of the Core Ultra 155H. With static ranges, the slowest core sets the finish time.
- Order is restored by **batch sequence number**. Each batch is decoded sequentially, and batches are written in order, so the output is in file order. **No timestamp merge is needed.**

## Concurrency rules
- **No shared mutable state on the hot path.**
  - A batch is owned by exactly one thread at a time: reader → one worker → writer.
  - Ownership passes through a queue's mutex, which provides happens-before ordering.
  - The symbol list is read-only.
  - Counters are per-batch and per-thread locals, summed by the writer.
- **Locks are per batch, not per message.**
  - A batch makes about 6 queue lock operations, about 1,500 per GB, against 8.8M messages per GB.
  - Measured queue wait is under 0.1% of worker time (see Results).
  - Lock-free queues would gain nothing here.
- **False sharing:**
  - Each `BoundedQueue` and each `Batch` is a separate `alignas(64)` heap object.
  - Per-thread stats sit in `alignas(64)` slots and are written once, at thread exit.
  - The shared `failed` flag has its own cache line and is read only once per batch.
  - Output buffers are MB-sized and reused.
- **Bounded memory:**
  - A pool of `P = 2N+4` batches; the reader blocks when it's empty.
  - Every queue has capacity P, so `push` never blocks.
  - The writer's `next` batch is always held by a worker or sitting in `work_q`, since P ≥ N+2. **So the pipeline can't deadlock.**
- **Errors:**
  - The first exception in any thread is recorded, and `work_q` and `free_q` are closed.
  - Every thread drains or exits, and the program exits 1 with the message.
  - The baseline instead aborts with `terminate`.
- **Order book state:** none. IEX DEEP price-level rows are independent snapshots, so the whole parse is parallel.

## The bottleneck the prototype found: C runtime locks
- **The first version reused `decode_messages.cpp` unchanged, and more threads made it *slower*.** On the 1 GB slice, 16 threads took 82 s, against 11.5 s for 1 thread. Yet queue wait was 0.07%.
- **The cause (inferred):** the workers were serialising on locks inside the C runtime, in the decode code, not in our queues.
  - `std::to_string(double)` on MinGW goes through `vsnprintf` → `__pformat` → `__gdtoa`. gdtoa's big-integer allocator (`Balloc`) is guarded by a **process-wide lock**. The week 1 profile shows this group is 31% of the time.
  - Each message also built several short-lived heap strings, which contend on the heap lock.
  - The measurements don't separate these two locks; removing both is what fixed the scaling.
- **The fix, used by default:** a decode-and-format path with **no locks and no heap allocation**.
  - `std::to_chars` for every number. libstdc++'s Ryu gives correctly rounded `%f`, the same bytes as `to_string`.
  - `string_view` for symbols.
  - Rows are appended straight into the batch buffer.
  - The **symbol filter runs before formatting.**
- **The old path stays available** as `--orig-decode`, for comparison.

## Correctness checks (all passing)
- **10k-packet slice:** threads 1/2/4/8 × batch sizes 4 MiB, 4 KiB and 64 B × ALL/sym.txt × fast/orig decode. **All 48 runs are byte-identical** to `iex_parser`.
  - The 64 B batch puts one packet in each batch and grows the buffer on every packet, which stresses the reorder logic.
  - Five more stress runs used 8 threads, 64 B batches and the minimum pool. All were identical.
- **1 GB slice (7.34M packets):** 1, 4 and 16 threads, ALL and sym.txt, byte-identical, with SHA-256 compared by [`compare_outputs.ps1`](../../benchmarks/compare_outputs.ps1).
  - The message count is 8,778,339, which matches gprof's exact call count from week 1.
  - **There are 0 IEX sequence gaps:** each packet's `first_msg_seq` (header offset 24) equals the previous packet's plus its message count, checked across batch boundaries too.
- **Bad input:**
  - pcapng → clear error, exit 1.
  - Missing file → exit 1.
  - Truncated last record → warning, the record is dropped, exit 0.
  - Corrupted IEX `payload_len` → error from the worker, clean shutdown and exit 1 at every thread count, with no hang.
- **ThreadSanitizer: 0 races in 19 runs** on Linux (gcc 13.5 in Docker, WSL2 kernel 6.6), using [`server/tests/run_tsan.sh`](../../tests/run_tsan.sh).
  - Covered: 2/4/8/16 threads × 4 MiB, 4 KiB and 64 B batches. The 64 B batches mean about 10,000 cross-thread hand-offs per run.
  - Also covered: sym.txt, `--orig-decode`, a truncated input, `read()` input, pinning (`--cpus`), and a pipe (`/dev/stdin`), which falls back to `read()`.
  - A one-off run of the corrupted-packet error path was also clean.
- **The Linux build's output is byte-identical to the Windows build's,** for ALL and for sym.txt.

### Week 3 checks (Nov 28)
- **Synthetic regression test** (`server/tests/test_iex_parsers.py`): 38/38 on Windows across the original, MT, native and PGO builds, and every MT mode. It needs no capture files.
- **Output validator** (`server/tests/validate_output.py`): PASS on the 10k, 1 GB and full-day AAPL outputs. Message IDs are unique and increasing across both files, and capture time never goes backwards, so timestamp ordering is now checked directly. Deliberately broken outputs are caught.
- **Integration with the team's tools** (`server/tests/integration_check.sh`) on the full 41 GB day, AAPL:
  - Asher's `csv_to_text_tick.py` converts all 113,197 rows, with sequence numbers strictly increasing.
  - Xinning's order-book validation (65 fields), replay summary (108 fields), quote intents and anomalies files come out **identical to her committed reports**, and her 21 unit tests pass.
  - So `iex_parser_mt` is a drop-in replacement for the parser output her week 2 work was built on.

## Known differences from the baseline (none affect real data)
- **A record shorter than 42 bytes is skipped.** The baseline desyncs on one.
- **A truncated final record is dropped with a warning.** The baseline decodes the zero-padded record.

## Full-day results (week 4: 2026-11-03, 41.3 GB, 303M packets)
Full tables, run commands and raw data: [`server/benchmarks/RESULTS.md`](../../benchmarks/RESULTS.md).

| | Windows | Linux (Docker) |
|---|---|---|
| All symbols: `iex_parser` → `iex_parser_mt` | 432.3 s → **33.6 s** (16 thr) / 40.1 s (8 thr): **12.9×** / 10.8× | 260.2 s → **40.6 s** (8 thr, `read`): **6.4×** |
| 5 symbols | 311.0 s → **13.9 s**: **22.4×** | 190.0 s → **18.3 s**: **10.4×** |
| Plain read of the file | 14.2 s | 18.1 s |

- **Correctness:** byte-identical to `iex_parser` on both platforms, for both symbol sets. `validate_output.py` passes on all 359.6M rows. 0 IEX sequence gaps.
- **The disk is the limit:**
  - The 5-symbol run takes as long as simply reading the file.
  - The all-symbol run reads 41 GB and writes 35.5 GB on one SSD. The reader is busy for the whole run while the workers idle 79–81%.
  - **So parallel writes (see "Next bottleneck") are not worth building:** the disk, not the writer thread, sets the pace.
- **`mmap` loses badly when the file isn't in memory:**
  - On the full day, Linux took 95–100 s at every thread count, against 40.6 s with `read()`; Windows took 60.9 s against 40.1 s.
  - The single reader thread takes every page fault from disk serially.
  - **So `--io auto` is now `read()` on every platform,** and `mmap` is opt-in for files known to be cached.
- **Settings that don't help:** 16 MiB batches are no better than the 4 MiB default (Windows full day: 38.7 s vs 40.1 s for ALL, and 18.2 s vs 15.2 s for sym.txt).

## Current results (Nov 28 2026, code `b108d9e`, includes the Message ID column)
**How these were measured:**
- Same laptop, **on AC power**: on Windows the battery was charging from 20% to 25%.
- 1 GB slice (7.34M packets). Each number is the median of 5 runs after a warm-up (3 runs for the baseline).
- Every parser, the original included, now writes the `Message ID` column, so the ALL output is 845.6 MB instead of 776.6 MB (+8.9%).
- Raw data:
  - Windows: [`server/benchmarks/bench_windows.csv`](../../benchmarks/bench_windows.csv), using `run_baseline.ps1`
  - Linux: [`bench_linux.csv`](../../benchmarks/bench_linux.csv), using `run_bench.sh` in Docker on WSL2, with the input on the VM's ext4 volume
- **Earlier runs** (`mt_prototype.csv`, and the sections below) were measured before the Message ID fix and before memory-mapped input existed.

| 1 GB slice | Windows 11 (`--io read`, the Windows default) | Linux (`--io mmap`, the Linux default at the time) |
|---|---|---|
| **ALL: original `iex_parser`** | 11.73 s ¹ | 7.52 s |
| ALL: MT, 1 thread | 1.40 s (8.4×) | 1.19 s (6.3×) |
| ALL: MT, 2 threads | 0.73 s | 0.66 s |
| ALL: MT, 4 threads | 0.41 s | 0.384 s |
| ALL: MT, 6 threads | **0.381 s (30.8×)** | 0.385 s |
| ALL: MT, 8 threads (default) | 0.394 s (29.8×) | **0.383 s (19.6×)** |
| ALL: MT, 16 threads | 0.42 s | 0.40 s |
| **sym.txt: original `iex_parser`** | 7.99 s | 4.17 s |
| sym.txt: MT, 1 thread | **0.293 s (27.3×)** | 0.222 s (18.8×) |
| sym.txt: MT, 2 threads | 0.31 s | **0.139 s (30.0×)**, 7.2 GB/s |
| sym.txt: MT, 8 threads (default) | 0.38 s | 0.141 s (29.6×) |
| Plain file read (no parsing) | about 5,500 MB/s (0.18 s) | 10 GB/s (0.10 s) |

¹ The Windows baseline had a 26% spread across its 3 runs (11.0–14.0 s). The Linux baseline's spread was under 1%.

**Other options, 1 thread / 8 threads:**

| | Windows ALL | Windows sym.txt | Linux ALL | Linux sym.txt |
|---|---|---|---|---|
| MT, the other IO mode (Windows `mmap` / Linux `read`) | 1.46 / 0.77 s | 0.50 / 0.48 s | 1.23 / 0.40 s | 0.240 / 0.223 s |
| `mt-native` (`-O3 -march=native -flto`) | 1.20 / 0.52 s ² | 0.316 / 0.317 s | 1.21 / 0.383 s | 0.225 / 0.143 s |
| `pgo` | 1.36 / 0.48 s ² | 0.281 / 0.305 s | 1.39 / 0.385 s | 0.236 / **0.127 s** |
| Pinned, `--cpus 0-9`, 8 threads | 0.51 s ² | 0.345 s | 0.376 s | 0.141 s |
| Old decoder (`--orig-decode`), 1 / 2 / 4 / 8 threads | 5.96 / 7.10 / 17.65 / 27.65 s | | | |

² Measured late in the Windows sweep with 14–30% spread. The same 8-thread `mt` configuration measured earlier in that sweep took 0.394 s, so these are probably power and thermal noise from the charging battery, not real slowdowns.

**What changed since Nov 16, and what still holds**
1. **Writing the Message ID column costs about 8% on ALL output** (Linux 0.353 → 0.383 s). That matches the 8.9% bigger output, because ALL runs are writer-bound. The filtered sym.txt run is unaffected, or slightly faster (0.148 → 0.139 s).
2. **Overall speedup vs the original parser** (which now also writes the column): **about 20× on Linux and about 30× on Windows for ALL; 30× and 27× for sym.txt.**
3. **On this cached 1 GB file, `mmap` wins on Linux** (sym.txt −24%, ALL −4%). *Superseded in week 4: on the full day, which doesn't fit in memory, `mmap` loses 2.4×, so `auto` is now `read()` everywhere (see "Full-day results").* **and still loses on Windows** (sym.txt +26% at 8 threads, +71% at 1 thread), so `--io auto` stays as it is.
4. **Threading scales about 3.1× (Linux) to 3.7× (Windows) for ALL** and levels off at 4–8 workers. Then one serial stage becomes the limit:
   - **Windows, `read`, 8 threads:** the reader, busy 0.36 s of a 0.37 s run.
   - **Linux, `mmap`:** the writer, busy for nearly the whole run.
   - **sym.txt on Linux** comes within 1.4× of a bare file read.
5. **`mt-native`, `pgo` and pinning give no consistent gain on this laptop.**
   - The best single figure is PGO for sym.txt on Linux: 0.127 s, about 10% better than `mt`, but with 17% spread.
   - PGO was *slower* on Linux ALL with 1 thread (1.39 vs 1.19 s).
   - So `make mt` stays the recommended build. Re-test the others on the target box (`LINUX_BOX_RUNBOOK.md` §4).

## Earlier results (Nov 16, before the Message ID fix and before `mmap`): `slice_1gb.pcap`
**How these were measured:**
- Same machine as BASELINE.md, **on AC power** (Balanced plan), measured Nov 16 2026 in one session.
- The baseline was re-measured in the same session: 10.20 s for ALL, close to week 1's 10.77 s.
- Each configuration got a warm-up run, then the **median of 5 runs** (3 for the baseline, 1 for `--orig-decode`). Run-to-run spread was 1–18%, mostly under 10%.
- Raw data: [`server/benchmarks/mt_prototype.csv`](../../benchmarks/mt_prototype.csv), the rows with `note` = `AC ...`.
- **The `run_baseline.ps1` stopwatch was fixed before these runs.** It used to poll the process every 100 ms, which added up to 0.1 s per run: noise for a 10 s run, but up to 30% of a 0.35 s one.
  - Rows labelled `AC poll100` were measured with the old poller.
  - Rows with no `AC` tag were measured on battery with the old poller.
  - Don't use either set.

| Build | Workers | ALL: wall (s) | MB/s | vs baseline | vs MT×1 | Peak MB | sym.txt: wall (s) | vs baseline |
|---|---|---|---|---|---|---|---|---|
| `iex_parser` -O2 (baseline) | 1 | 10.20 | 98 | 1.0× | | 1,511 | 7.41 | 1.0× |
| MT, `--orig-decode` | 1 | 6.97 | 144 | 1.5× | | 62 | | |
| MT, `--orig-decode` | 2 | 7.60 | 132 | 1.3× | 0.92× | 76 | | |
| MT, `--orig-decode` | 4 | 17.85 | 56 | 0.6× | 0.39× | 108 | | |
| MT, `--orig-decode` | 8 | 28.20 | 35 | 0.4× | 0.25× | 170 | | |
| **MT, fast decode** | 1 | 1.18 | 846 | 8.6× | 1.0× | 61 | **0.265** | **28.0×** |
| | 2 | 0.64 | 1,576 | 16.1× | 1.86× | 76 | 0.272 | 27.2× |
| | 4 | 0.39 | 2,601 | 26.5× | 3.07× | 108 | 0.279 | 26.5× |
| | **6** | **0.369** | **2,714** | **27.6×** | **3.21×** | 140 | 0.285 | 26.0× |
| | 8 (default) | 0.375 | 2,666 | 27.2× | 3.15× | 169 | 0.298 | 24.9× |
| | 12 | 0.39 | 2,594 | 26.4× | 3.06× | 231 | 0.305 | 24.3× |
| | 16 | 0.41 | 2,470 | 25.2× | 2.92× | 292 | 0.316 | 23.4× |
| | 22 | 0.43 | 2,341 | 23.8× | 2.76× | 382 | 0.334 | 22.2× |

- **Peak MB** is the working set, polled about every 10 ms.
- **For comparison:** a plain file read (`measure_disk_read.ps1`, same session) runs at about **6,200 MB/s**, which is 0.16 s per GB.

**What the numbers say**
1. **The decoder change matters more than threading.**
   - With the original decode functions, adding threads makes it slower: 8 workers are 4× slower than 1, because of lock contention inside the C runtime.
   - On one thread, the lock-free decoder is **5.9× faster** than the original functions in the same pipeline.
   - It also lets threads scale: 1.86× at 2 workers and **3.2× at 4–8 workers**.
2. **MT×1 with the original decoder is already 1.5× faster than the baseline.** That comes from three things:
   - no per-packet or per-message vector copies
   - per-batch output buffers instead of one ever-growing 777 MB string
   - reading and writing overlapped with decoding
3. **Scaling stops at about 4 workers. The single reader is the limit (Amdahl).**
   - At 8 workers (ALL), the reader is busy 0.32 s of a 0.34 s run, while the workers wait **50%** of the time for batches.
   - With sym.txt, decode is so cheap that the reader is the limit from 1 worker on. The reader runs about 0.26 s per GB, against 0.16 s for a bare read. The whole sym.txt run is within **1.65×** of just reading the file. ALL is within 2.3×, because it also writes 777 MB of CSV.
   - Past 6–8 workers it gets slightly slower, likely because extra threads compete with the reader and writer for P-cores, and memory grows.
   - 4–8 workers are within noise of each other. The default is `min(8, hardware threads)`.
4. **Peak memory falls from 1.5 GB to 60–170 MB.** It is now bounded by the batch pool, not by output size.
5. **Queue locks are not a cost:** worker queue wait was 0.07% when decode-bound. When the workers do wait, it's because the reader can't keep up, not because of lock overhead.
6. **On battery (earlier run, same day) the shape was the same,** but everything was about 2× slower. The baseline took 20.1 s, and MT×8 about 0.6 s.

**Next steps if more speed is needed** (week 4)
- **The reader is now the bottleneck.** Memory-mapping the input would let the reader only walk headers, and workers read the mapped pages directly. That removes the reader's copy.
- **Or use two readers,** each on half of the file, joined at a pre-scanned record boundary.

## Linux target: memory-mapped input, pinning, CPU-tuned builds
The end goal is **offline parsing on a dedicated Linux box built for HFT workloads**. That makes throughput the goal (GB/s), not per-packet latency. These options were added so the parser can be tuned on that box without code changes. A step-by-step guide is in [`LINUX_BOX_RUNBOOK.md`](LINUX_BOX_RUNBOOK.md).

| Option | What it does |
|---|---|
| `--io auto` (default) | `read()` on every platform since week 4. Before that it was `mmap` on Linux, but that lost 2.4× on the full day; see "Full-day results". |
| `--io mmap` | Maps the whole file read-only with `MADV_SEQUENTIAL`, plus `MADV_WILLNEED` readahead 8 batches ahead. A batch is just a range of the mapping, so **the reader only walks record headers and copies nothing.** |
| `--cpus 2-11` | Pins the reader to the first CPU in the list, the writer to the second, and workers to the rest, wrapping round if the list is short. Use it with the box's isolated cores. |
| `make mt-native` | `-O3 -march=native -flto=auto`. Build it *on* the box. |
| `make pgo PGO_TRAIN=<pcap>` | `mt-native` plus profile-guided optimization, trained on ALL and sym.txt runs. |
| `-ffp-contract=off` (all MT builds) | Stops `-march=native` from fusing `(ts_sec*1e9)+(ts_usec*1e3)` into an FMA, which rounds differently and would change the timestamps |
| `Peak RSS` line | The parser now reports its own peak memory: `getrusage` on Linux, `GetProcessMemoryInfo` on Windows |

### Correctness
- **Windows:** 116/116 runs on the 10k slice are byte-identical, covering 3 builds × `mmap`/`read` × 1/2/8 threads × 3 batch sizes × ALL/sym, plus `--orig-decode` and pinned runs. On the 1 GB slice, all 12 build × IO × thread configurations are byte-identical.
- **Linux:** all 24 build × IO × thread × symbol combinations on the 1 GB slice, plus a `cat | parser /dev/stdin` pipe, are byte-identical to the Linux build of `iex_parser`.
- **ThreadSanitizer: 19/19 clean.** That now includes `read()` input, pinning, and the pipe falling back to `read()`.

### Earlier Linux results (Nov 16, before the Message ID fix; current numbers are in "Current results" above)
These are a stand-in until the real box is available: the same Core Ultra 7 155H, with 22 CPUs and 15 GB visible to the Linux VM. The input sits on the VM's ext4 volume, not on a Windows folder. Each number is the median of 5 runs after a warm-up (3 for the baseline). Raw data: [`server/benchmarks/bench_linux.csv`](../../benchmarks/bench_linux.csv). A plain `dd` read of the file runs at 11 GB/s, which is 0.09 s.

| 1 GB slice | Baseline `iex_parser` | MT `mmap`, 1 thread | MT `read`, best | **MT `mmap`, best** | Speedup vs baseline |
|---|---|---|---|---|---|
| ALL | 6.85 s | 1.18 s | 0.38 s (4–6 thr) | **0.353 s** (6 thr) | **19.4×** |
| sym.txt | 4.18 s | 0.216 s | 0.180 s (2 thr) | **0.148 s** (2 thr) = 6.8 GB/s | **28.2×** |

- **On Linux, `mmap` beats `read()`** by 18% with sym.txt and about 8% with ALL. The reader's busy time falls from 0.37 s to 0.15 s per GB, because there is no copy and Linux maps 16 pages per fault.
- **With sym.txt, the run is within 1.6× of just reading the file.**
- **With ALL, the bottleneck has moved to the writer:** busy 0.337 s of a 0.352 s run, copying 777 MB of CSV into the page cache from one thread.
- **`mt-native` and PGO help single-threaded decode by about 8%** (1.18 s → 1.09 s with ALL), and do nothing at 8 threads, where the reader and writer are the limit. **Pinning** (`--cpus 0-9`) is within noise here.
- **Peak RSS with `mmap` reads about 1.1 GB, because touched file pages count toward RSS.** Those pages are clean page cache that the kernel can drop at any time. The parser's own memory is the `read()` figure: about 190 MB at 8 threads.
- **On Windows `mmap` was slower** (0.37 s vs 0.28 s, sym.txt, 8 threads): Windows takes one page per fault, and the reader takes all the faults. Hence `auto` = `read` there.

### Next bottleneck: the writer (ALL output)
- **The fix would be parallel positional writes.** The writer keeps assigning each batch its file offset in sequence order, which is cheap. A few writer threads then `pwrite` batches at their offsets in parallel. The output stays byte-identical.
- **Only worth it if full ALL-symbol output is the main use.** For a full day with ALL, that's about 32 GB of CSV, so the box's NVMe write speed will cap the run anyway once the page cache's dirty limit fills. **Measure on the box first**, cold cache, full-day file.
- **Decision (week 4): not built.** On the full day the disk is the limit, not the writer thread (see "Full-day results"). Revisit only if the box's disks are much faster than its single-thread write rate.

## Open issues
- **Fixed: `Message ID` header/data mismatch** (SETUP_NOTES §8, KNOWN_ISSUES E1). All three parsers now write the column. See "Message ID" above.
- **`sym.txt` has CRLF line endings on Windows checkouts** (`core.autocrlf=true`).
  - On Linux, including the Vagrant VM, which shares the Windows folder, the original `iex_parser` keeps the `\r`, so `"AAPL\r"` matches nothing: **a filtered run silently writes no rows.**
  - `iex_parser_mt` strips the `\r`, and `.gitattributes` now checks `sym.txt` out with LF.
  - Still open: the same one-line `\r` strip in `iex_parser.cpp`, for symbol files that don't come from git.
- **Full-day (41 GB) benchmark and correctness check** (week 4 plan).
