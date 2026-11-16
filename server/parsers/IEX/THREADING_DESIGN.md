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
- **Not yet:** ThreadSanitizer. `make tsan` needs Linux (the Vagrant VM or a gcc container).

## Known differences from the baseline (none affect real data)
- **A record shorter than 42 bytes is skipped.** The baseline desyncs on one.
- **A truncated final record is dropped with a warning.** The baseline decodes the zero-padded record.

## Results: `slice_1gb.pcap` (1.00 GB, 7.34M packets, 8.78M IEX messages)
**How these were measured:**
- Same machine as BASELINE.md, measured Nov 16 2026 in one session, **on battery power**.
- The baseline was re-measured in the same session. It took 20.1 s, against 10.8 s on AC in week 1, so **compare within this table only**.
- Each configuration got a warm-up run, then the **median of 5 runs** (3 for the baseline, 1 for `--orig-decode`). Run-to-run spread was 3–22%.
- Raw data: [`server/benchmarks/mt_prototype.csv`](../../benchmarks/mt_prototype.csv).

| Build | Workers | ALL: wall (s) | MB/s | vs baseline | vs MT×1 | Peak MB | sym.txt: wall (s) | vs baseline |
|---|---|---|---|---|---|---|---|---|
| `iex_parser` -O2 (baseline) | 1 | 20.08 | 50 | 1.0× | | 1,511 | 12.68 ¹ | 1.0× |
| MT, `--orig-decode` | 1 | 10.08 | 99 | 2.0× | | 62 | | |
| MT, `--orig-decode` | 2 | 13.41 | 75 | 1.5× | 0.75× | 76 | | |
| MT, `--orig-decode` | 4 | 28.33 | 35 | 0.7× | 0.36× | 108 | | |
| MT, `--orig-decode` | 8 | 52.90 | 19 | 0.4× | 0.19× | 170 | | |
| **MT, fast decode** | 1 | 2.29 | 438 | 8.8× | 1.0× | 61 | 0.47 | 27× |
| | 2 | 1.16 | 864 | 17.3× | 1.97× | 77 | 0.47 | 27× |
| | 4 | 0.81 | 1,229 | 24.7× | 2.81× | 108 | 0.48 | 27× |
| | 6 | 0.61 | 1,652 | 33.1× | 3.77× | 140 | 0.57 | 22× |
| | **8 (default)** | **0.60** | **1,671** | **33.5×** | **3.82×** | 169 | 0.59 | 22× |
| | 12 | 0.70 | 1,428 | 28.6× | 3.26× | 230 | 0.60 | 21× |
| | 16 | 0.71 | 1,402 | 28.1× | 3.20× | 291 | 0.60 | 21× |
| | 22 | 0.72 | 1,394 | 28.0× | 3.18× | 382 | 0.62 | 20× |

¹ The baseline sym.txt runs had a 62% spread on battery.
- **Peak MB** is the working set polled every 100 ms, so sub-second runs are under-sampled. Treat it as a rough figure.
- **For comparison:** a plain file read (`measure_disk_read.ps1`, same session) runs at about 3,600 MB/s, which is 0.28 s per GB.

**What the numbers say**
1. **The decoder change matters more than threading.**
   - With the original decode functions, adding threads makes it slower: 8 workers are 5× slower than 1, because of lock contention inside the C runtime.
   - The lock-free decoder is 4.4× faster than the original decode functions on a single thread.
   - It also lets threads scale: 1.97× at 2 workers and 3.8× at 6–8 workers.
2. **MT×1 with the original decoder is already 2× faster than the baseline.** That comes from three things:
   - no per-packet or per-message vector copies
   - per-batch output buffers instead of one ever-growing 777 MB string
   - reading and writing overlapped with decoding
3. **Scaling stops at 6–8 workers. The single reader is the limit (Amdahl).**
   - At 8 workers (ALL), the reader is busy 0.50 s of a 0.66 s run, while the workers wait 26% of the time for batches.
   - With sym.txt, decode is so cheap that the reader is the limit from 1 worker on. It runs about 0.40 s per GB, about 70% of raw read speed. The whole run is within 1.7× of just reading the file.
   - Past 8 workers it gets slightly slower, likely because extra threads compete with the reader and writer for P-cores. Memory grows too, so the default is `min(8, hardware threads)`.
4. **Peak memory falls from 1.5 GB to 60–170 MB.** It is now bounded by the batch pool, not by output size.
5. **Queue locks are not a cost:** worker queue wait was 0.07% when decode-bound. When the workers do wait, it's because the reader can't keep up, not because of lock overhead.

**Next steps if more speed is needed** (only when I/O-bound; week 4)
- **Memory-map the input.** The reader would then only walk headers, and workers would read the mapped pages directly. That removes the reader's copy, its main cost.
- **Or use two readers,** each on half of the file, joined at a pre-scanned record boundary.
- **Re-run on AC power** before quoting final numbers.

## Open issues
- **`Message ID` header/data mismatch (SETUP_NOTES §8):** kept on purpose so the output stays byte-identical to the baseline. Fix it in both parsers at once: either write the column or drop it from the header, together with `format.cfg`'s `symbol_index`.
- **ThreadSanitizer run on Linux.**
- **Full-day (41 GB) benchmark and correctness check** (week 4 plan).
