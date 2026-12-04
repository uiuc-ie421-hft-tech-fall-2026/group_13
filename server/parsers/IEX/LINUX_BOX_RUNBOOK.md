# Running `iex_parser_mt` on the Linux box

A step-by-step guide for when we get access to the dedicated Linux box. Everything here was tested on Linux (gcc 13.5, kernel 6.6) in Docker. Only the numbers will differ. Design and results so far: [`THREADING_DESIGN.md`](THREADING_DESIGN.md).

## 0. What the box needs
- **gcc 11 or newer**, because floating-point `std::to_chars` needs it. Plus `make` and `git`. On RHEL/Rocky, check `gcc --version`; if it's older, use `gcc-toolset-13` (`scl enable gcc-toolset-13 bash`).
- **`editcap` / `capinfos`** (package `wireshark-cli` or `wireshark-common`), only if the captures still need converting from pcapng.
- **sudo,** for cold-cache benchmarks and for reading CPU and NUMA settings. Optional.
- **Captures on local NVMe,** not on NFS or a network share.

## 1. Record the machine (send this back with the results)
```bash
{ uname -r; lscpu; numactl --hardware 2>/dev/null; free -g; lsblk -d -o NAME,MODEL,SIZE,ROTA;
  cat /sys/devices/system/cpu/isolated; cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null;
  cat /sys/kernel/mm/transparent_hugepage/enabled; gcc --version | head -1; } > box_specs.txt 2>&1
```
The parts that matter most:
- **cores and sockets**
- **NUMA nodes:** which cores and which memory belong to each socket
- **isolated cores** (`isolcpus=`): cores the OS keeps free for our threads
- **CPU governor:** this should be `performance`
- **NVMe model**

## 2. Build
```bash
git clone <team fork> && cd group_02_project-fork && git checkout evan/week2-mt-parser
cd server/parsers/IEX/src
make release mt mt-native                      # iex_parser.out, iex_parser_mt.out, iex_parser_mt_native.out
make pgo PGO_TRAIN=/data/slice_1gb.pcap        # iex_parser_mt_pgo.out (about 15 s of training runs)
```
- **`mt-native` and `pgo` are tuned to the CPU they are built on,** so build them on the box itself.
- Every MT build uses `-ffp-contract=off`. Keep it if you change any flags, or the timestamps can change.

## 3. Check correctness on the box (5 minutes)
```bash
bash ../../../tests/run_tsan.sh /data/slice_10k.pcap      # expect "TSan: 19/19 runs clean"
S=/data/slice_1gb.pcap; SYM=../sym.txt; mkdir -p /tmp/chk && cd /tmp/chk
$OLDPWD/iex_parser.out $S ref ALL >/dev/null
for exe in iex_parser_mt iex_parser_mt_native iex_parser_mt_pgo; do for io in mmap read; do
  $OLDPWD/$exe.out $S out ALL --io $io >/dev/null
  cmp -s ref_trd.csv out_trd.csv && cmp -s ref_prl.csv out_prl.csv && echo "OK   $exe $io" || echo "DIFF $exe $io"
done; done; cd -
```
- **Every line should say `OK`.**
- If `run_tsan.sh` reports `setarch -R not permitted`, run it with `sudo`, or ask for the `personality` syscall to be allowed. gcc 13's TSan needs address randomization turned off on 6.6+ kernels.

## 4. Benchmark
`server/benchmarks/run_bench.sh` does a warm-up, then N timed runs, and appends one CSV row per run (host, kernel, CPU, git sha, arguments, wall time, MB/s, peak RSS).
```bash
cd server/benchmarks
B=../parsers/IEX/src; S=/data/slice_1gb.pcap; RB="bash run_bench.sh -i $S -c bench_box.csv -o /data/bench_out -w"
mkdir -p /data/bench_out
for m in ALL ../parsers/IEX/sym.txt; do
  $RB -e $B/iex_parser.out -s $m -r 3 -n baseline
  for io in mmap read; do for t in 1 2 4 6 8 12 16 24 32; do
    $RB -e $B/iex_parser_mt.out -s $m -a "--threads $t --io $io" -n sweep
  done; done
  for exe in iex_parser_mt_native iex_parser_mt_pgo; do $RB -e $B/$exe.out -s $m -a "--threads 8" -n build; done
done
```
- **Cut the thread list to the box's core count.** Use `-o` to send the output CSVs to the same fast disk.
- **Cold cache** (data really read from NVMe): add `-C` and run with sudo. Cold numbers are the realistic ones for a new capture.
- **Full day:** repeat the best two or three configurations on the 41 GB file with `-r 1`, warm and cold. It writes about 3.6M rows with sym.txt, or about 32 GB of CSV with ALL, so check free disk space first.

## 5. Tuning, in order of likely payoff
1. **Thread count.** Pick the knee of the sweep. On the laptop it was 2 workers for sym.txt and 6 for ALL. A box with fast cores and memory may want more.
2. **Pin to isolated cores, on one NUMA node:**
   ```bash
   numactl --cpunodebind=0 --membind=0 $B/iex_parser_mt.out $S out ALL --threads 8 --cpus 2-11
   ```
   - `--cpus` order: reader, writer, then workers.
   - Use cores from `/sys/devices/system/cpu/isolated` on the NUMA node that's closest to the NVMe (`cat /sys/block/nvme0n1/device/numa_node`).
   - Pinning mostly cuts run-to-run variation; compare the spread, not just the median.
3. **Input mode:** the default is `read()`.
   - Only switch to `--io mmap` if the sweep shows it's faster *on a cold run*.
   - On the laptop, `mmap` was 2.4× slower on the full day, because the file came from disk, but faster when the file was already cached.
   - A box with much more RAM than the capture, or a capture parsed right after copying, may behave differently.
4. **Batch size:** try `--batch-bytes` 1, 4 (the default), 16 and 64 MiB. Bigger batches mean fewer hand-offs but more memory, which is about `pool × (batch + its output)`.
5. **The `performance` CPU governor** (`cpupower frequency-set -g performance`), if the box isn't already set up that way.
6. **If ALL-symbol runs are writer-bound** (the parser's summary shows `writer` busy ≈ wall): that is where parallel positional writes would help (THREADING_DESIGN.md, "Next bottleneck"). Compare the writer's busy time with the cold-cache NVMe write speed first. If the disk is the limit, more writer threads won't help.

## 6. What to send back
- `box_specs.txt`
- `server/benchmarks/bench_box.csv`
- the per-thread summary (`reader` / `worker` / `writer` busy and wait lines) from one run of the best configuration, for ALL and for sym.txt
