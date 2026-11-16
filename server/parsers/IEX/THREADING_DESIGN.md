# IEX parser: threading design

**Author:** Evan Carl (Group 13), week 2, Nov 16 2026
**Code:** [`src/iex_parser_mt.cpp`](src/iex_parser_mt.cpp), branch `evan/week2-mt-parser`
**Baseline it is measured against:** [`server/benchmarks/BASELINE.md`](../../benchmarks/BASELINE.md)

## Goal and contract
- **Parse a multi-GB IEX DEEP pcap using all cores.**
- **Output contract:** `<prefix>_trd.csv`, `<prefix>_prl.csv` and `<prefix>.txt` are **byte-identical** to the single-threaded `iex_parser`, with the same columns, formatting and row order (file order). So loaders and downstream tools need no changes, and correctness is checked with a hash.
- **Same command line,** plus optional `--threads N`, `--batch-bytes B` and `--pool P`.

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
  - It `fread`s about 4 MiB at a time and walks the 16-byte record headers to cut at the last complete record. The partial tail, less than one packet, carries over to the next batch.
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
- **ThreadSanitizer: 0 races in 15 runs** on Linux (gcc 13.5 in Docker, WSL2 kernel 6.6), using [`server/tests/run_tsan.sh`](../../tests/run_tsan.sh).
  - Covered: 2/4/8/16 threads × 4 MiB, 4 KiB and 64 B batches. The 64 B batches mean about 10,000 cross-thread hand-offs per run.
  - Also covered: sym.txt, `--orig-decode` and a truncated input.
  - A one-off run of the corrupted-packet error path was also clean.
- **The Linux build's output is byte-identical to the Windows build's,** for ALL and for sym.txt.

## Known differences from the baseline (none affect real data)
- **A record shorter than 42 bytes is skipped.** The baseline desyncs on one.
- **A truncated final record is dropped with a warning.** The baseline decodes the zero-padded record.

## Results: `slice_1gb.pcap` (1.00 GB, 7.34M packets, 8.78M IEX messages)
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

## Open issues
- **`Message ID` header/data mismatch (SETUP_NOTES §8):** kept on purpose so the output stays byte-identical to the baseline. Fix it in both parsers at once: either write the column or drop it from the header, together with `format.cfg`'s `symbol_index`.
- **`sym.txt` has CRLF line endings on Windows checkouts** (`core.autocrlf=true`).
  - On Linux, including the Vagrant VM, which shares the Windows folder, the original `iex_parser` keeps the `\r`, so `"AAPL\r"` matches nothing: **a filtered run silently writes no rows.**
  - `iex_parser_mt` strips the `\r`.
  - To fix it at the source, add `*.txt text eol=lf` (or `sym.txt eol=lf`) to `.gitattributes`, and give the original parser the same one-line fix.
- **Full-day (41 GB) benchmark and correctness check** (week 4 plan).
