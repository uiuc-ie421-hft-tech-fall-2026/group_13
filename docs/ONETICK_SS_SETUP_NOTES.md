# Setup Notes: First End-to-End IEX Run

**Goal:** one clean, documented, repeatable run of the pipeline for **IEX DEEP, 2026-11-03, symbol AAPL**:

```
PCAP file ──(IEX parser)──▶ CSV ticks ──(OneTick ASCII loader)──▶ OneTick DB ──(Strategy Studio OneTick source)──▶ backtest
 station 1                                station 2                                         station 3
```

**Owner:** Asher (Group 13 lead; stations 2–3). Notes kept with Claude Code.
**Branch:** `setup/iex-single-day-run` (local only; nothing committed or pushed yet).
**Code base:** everything in the repo is from the Fall 2024 Group 02 project, unchanged and unverified by Group 13 except where this file says so.
**Problems in other people's areas** are tracked in [`KNOWN_ISSUES.md`](KNOWN_ISSUES.md).

---

## Status at a glance

| Step | Status | Notes |
|---|---|---|
| 0. Machine and data check | ✅ Done | Apple Silicon Mac; data is pcapng; disk nearly full (see §1) |
| 1. Environment (VM + OneTick + Strategy Studio) | ⛔ **Blocked** | Needs files from Prof. Lariviere, and an x86 environment (see §5) |
| 2. Parse IEX file for AAPL | ✅ **Done** (2026-11-10) | 2 min 12 s for the full day; output validated (§3.4). Two minimal parser fixes, one tool install |
| 3. Load into OneTick and query back | ⏳ Not started | Needs step 1. Loader format needs a PRL section (§6) |
| 4. Strategy Studio replay | ⏳ Not started | Needs step 1, and the OneTickSSTest repo |

---

## 1. Machine and data facts (2026-11-10)

| Item | Value | Why it matters |
|---|---|---|
| CPU | Apple M4 Pro (**arm64**), 12 cores, 24 GB RAM | OneTick and Strategy Studio are **x86-64 Linux** programs. VirtualBox on Apple Silicon can't run the course's x86 Vagrant box. |
| macOS | 27.0.1 | |
| Free disk | **~25 GB of 460 GB (95% full)** | The decompressed PCAP alone is 46.8 GB. There's no room for a second converted copy, so everything is streamed. |
| Tools present | Docker Desktop 28.3.3 (arm64), Homebrew, Apple clang 21 / `g++` | No Vagrant, no VirtualBox |
| Data file | `~/Documents/IEX_DATA/data_feeds_20261103_20261103_IEXTP1_DEEP1.0.pcap` (46,773,201,420 bytes) | Plus the original `.pcap.gz` (9.9 GB) |
| Data format | **pcapng** (first bytes `0a 0d 0d 0a`) | The IEX parser only reads classic **pcap**. It has to be converted on the fly (§3). |
| Professor files on this Mac | None found (OneTick tarballs, licenses, Strategy Studio tarballs) | Blocks steps 1, 3 and 4 |

> 💡 **Free 9.9 GB:** the `.pcap.gz` duplicates the decompressed `.pcap`. Deleting it (or moving it to an external drive) gives breathing room. It hasn't been deleted; your call.

---

## 2. Background, in plain language

- **PCAP / pcapng:** a recording of network packets, like a tape of everything IEX broadcast that day. *pcap* is the old file format; *pcapng* ("next generation") is newer and laid out differently. Tools have to know which one they're reading.
- **IEX DEEP:** IEX's market-data feed. It reports **trades** (message type `T`) and **price-level updates** (types `8` = bid side, `5` = ask side): "at price X there are now Y shares waiting." That's **Level 2** data, the order book summed by price, not individual orders.
- **The three timestamps in each parsed row:**
  1. **Packet Capture Time:** when the recording machine saw the packet.
  2. **Send Time:** when IEX sent it.
  3. **Raw Timestamp:** when the event happened inside IEX's matching engine.
- **T and PRL:** OneTick's names for trade ticks and price-level ticks. Strategy Studio is configured to read those two tick types from a OneTick database called `IEX` (`strategystudio/backup_files/backtester_config.txt`).

---

## 3. Step 2: parsing the IEX file for AAPL

### 3.1 Building the parser

**First attempt:** the build command from `server/parsers/IEX/src/README.md`.

> ❌ **Error 1:** `fatal error: '/vagrant/utils/logger.h' file not found`
> **Cause:** the source files include the logger by an absolute path that only exists inside the Vagrant VM (where `server/` is mounted at `/vagrant`).
> **Fix (minimal, authorized by Asher):** in `iex_parser.cpp` and `decode_messages.cpp`, changed
> `#include "/vagrant/utils/logger.h"` → `#include "../../../utils/logger.h"`.
> The relative path points to the same file inside the VM too, so the VM build still works. (`iex_parser_split.cpp` was not changed; it isn't used for this run.)

**Build command** (run from `server/`):
```bash
mkdir -p ~/Documents/IEX_DATA/parsed/bin
g++ -std=c++17 -O2 utils/logger.cpp parsers/IEX/src/decode_messages.cpp parsers/IEX/src/iex_parser.cpp \
    -o ~/Documents/IEX_DATA/parsed/bin/iex_parser.out
```
- `g++ ... -o <file>` compiles the three C++ source files into one program.
- `-std=c++17` picks the C++ language version; `-O2` turns on normal optimizations.
- The program goes in the data folder, not the repo, so compiled files never get committed.

### 3.2 Feeding it the pcapng file

The parser expects classic pcap. The original pipeline converts with `tcpdump -r <in> -w -`, where `-r` reads a capture file and `-w -` writes a capture to standard output, so it can be piped (`|`) straight into the parser without storing a converted copy.

> ❌ **Error 2:** `libc++abi: terminating due to uncaught exception of type std::runtime_error: Invalid parser state; the length of UDP packet payload should be forty plus the payload_len within IEX header`
> **Cause:** macOS's built-in `/usr/sbin/tcpdump` (Apple version 161) **writes pcapng again** when the input is pcapng. Its output started with `0a 0d 0d 0a`, not the classic-pcap magic `d4 c3 b2 a1`. The parser then read pcapng block headers as if they were packet headers. On Linux (the VM), `tcpdump` writes classic pcap, so the original group never saw this. The packets themselves are normal (14-byte Ethernet + 20-byte IPv4 + 8-byte UDP + 40-byte IEX header), checked with `tcpdump -nn -e -xx -c 3`.
> **Fix (environment only, no code change):** installed the standard tcpdump: `brew install tcpdump` → `/opt/homebrew/bin/tcpdump` 4.99.7 (libpcap 1.11.0). Its output starts with `d4 c3 b2 a1 02 00 04 00` (classic pcap, microsecond timestamps). The full path is always used, so the system tcpdump is untouched.
> ⚠️ **Side effect:** Homebrew also installed `openssl@4` and unlinked `openssl@3`'s command-line links. Programs that depend on openssl@3 still find it under `/opt/homebrew/opt/openssl@3`. If something OpenSSL-related breaks, `brew link openssl@3` puts it back.

### 3.3 Checking the output (smoke test on the first 2 million packets)

```bash
/opt/homebrew/bin/tcpdump -r <pcap> -w - -c 2000000 | iex_parser.out /dev/stdin <outprefix> AAPL.txt
```
(`-c 2000000` stops after 2M packets. `/dev/stdin` tells the parser to read from the pipe. `AAPL.txt` is a one-line file containing `AAPL`, so only AAPL is kept.)

It ran in under a second: 810 AAPL trades and 2,881 price-level updates. But comparing the rows to the 2023 sample data in `server/dataloaders/example_data/` showed:

> ❌ **Error 3:** every data row had **one fewer column than the header**. The `Message ID` column was missing, so everything after it shifted left:
> ```
> header: Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Size,Price,...
> row:    1793711378530599936,1793711341530581295,1793711341530404735,T,AAPL,67,325.330000,...
> ```
> **Why it matters:** the OneTick format file reads the tick type from column 4 and the symbol from column 5. With the shift, the loader would see `AAPL` where it expects `T`, and load **nothing**. The compiler had warned about it: `warning: unused variable 'message_id'`.
> **Fix (minimal, authorized by Asher):** in `iex_parser.cpp`, added `to_string(message_id) + ","` back into the three `message_string` lines (trades, bids, asks). After the fix: trades have 10 columns and PRL has 11, matching the headers and the 2023 sample.
> Reported in KNOWN_ISSUES.md (E1) for Evan. The same bug remains in `iex_parser_split.cpp`.

**Exact code changes so far** (`git diff --stat`): `decode_messages.cpp` 1 line, `iex_parser.cpp` 4 lines. Nothing else in the repo was changed.

### 3.4 Full-day run

```bash
D=~/Documents/IEX_DATA
/opt/homebrew/bin/tcpdump -r $D/data_feeds_20261103_20261103_IEXTP1_DEEP1.0.pcap -w - 2>tcpdump.err \
  | $D/parsed/bin/iex_parser.out /dev/stdin $D/parsed/full/20261103 $D/parsed/AAPL.txt
```
Output:
- `parsed/full/20261103_trd.csv`: trades
- `parsed/full/20261103_prl.csv`: price levels
- `parsed/full/20261103.txt`: the list of those two files, which the loader script reads
- `parsed/full/run.log`: progress and timing

**Result:** exit code 0, **2 min 12 s** wall time, ~300 million packets, no errors. `tcpdump.err` only shows its normal banner; `run.log` shows `Unable to open file` once, which is the logger looking for `/vagrant/logfile.log` (harmless outside the VM).

| File | Rows (excl. header) | Size |
|---|---|---|
| `20261103_trd.csv` | 37,651 trades | 4.6 MB |
| `20261103_prl.csv` | 75,546 price-level updates | 7.4 MB |

**Validation** (`python3 ~/Documents/IEX_DATA/parsed/tools/check_parsed.py ~/Documents/IEX_DATA/parsed/full/20261103`, a read-only check script):

| Check | Trades | Price levels |
|---|---|---|
| Every row has the header's column count | ✅ 10 | ✅ 11 |
| Only AAPL, only the expected tick type | ✅ `T` | ✅ `PRL` |
| Time coverage (IEX event time, ET) | 08:09:01 → 16:50:01 | 08:00:25 → 16:57:37 |
| Regular-hours trades | 37,510, first 09:30:00.143, last 15:59:59.632 | — |
| Rows ever go backwards in time (capture / send / IEX time) | ✅ never | ✅ never |
| Rows with the same timestamp as the previous row (capture time) | 916 | 16,051 |
| Price range | $323.26 – $334.48 (VWAP $330.52) | $130.00 – $358.00 (includes far-from-market resting levels) |
| Volume | 1,814,925 shares | — |
| Sides | — | 40,821 bid, 34,725 ask |
| Record type | — | 43,943 `R` (level set), 31,603 `Z` (level removed); every `Z` has size 0 ✅ |
| Event flag | — | 59,517 `1` (update complete), 16,029 `0` (part of a multi-step update) |

**Conclusion:** the parsed AAPL data is complete for the session and internally consistent. It is ready for loading once OneTick exists.

**To repeat this step from scratch:** run §3.1 (build), create `~/Documents/IEX_DATA/parsed/AAPL.txt` containing the single line `AAPL`, run the command above, then run the check script.

---

## 4. Interesting things noticed (worth knowing)

**O1. The capture clock in this file is 37 seconds fast.** For every row, Packet Capture Time − IEX Send Time is between 37.000013 s and 37.024 s (median 37.000015 s). IEX's own times are right: regular trading starts at exactly 09:30:00.14 ET by the IEX timestamp. 37 s is exactly the current gap between atomic time (TAI) and UTC, so the recording machine's clock was probably set to TAI. *That's a hypothesis, not confirmed.*
→ **Decision for loading:** `server/dataloaders/format.cfg` uses `time_index=0` (capture time) as each tick's time in OneTick. Left as is, every tick would be stored 37 s late (the open would appear at 09:30:37). **Recommendation:** use `time_index=3` (IEX event time) or `time_index=1` (IEX send time). This is a loader setting (Asher's area), not a parser change.

**O2. Order is preserved, but there are many ties.** No timestamp column ever goes backwards within a file. Many rows share a timestamp because one network packet often carries several messages (16,051 PRL ties on capture time). Capture times are also rounded to 256 ns by the parser (KNOWN_ISSUES E5). When OneTick replays the trade and price-level streams together, the order of a trade and a book update with the *same* timestamp is up to OneTick and Strategy Studio. Keep that in mind if results look off by one event.

**O3. Some book updates come in pieces.** 16,029 price-level rows have event flag `0`, meaning "more changes for this same event are coming." The book is only consistent after the matching flag-`1` row. Whether Strategy Studio waits for flag `1` is unknown; worth checking during replay (and for Xinning's book checks).

**O4. IEX's internal delay is small.** IEX event time → send time: median about 68–74 µs, max about 44 ms.

**O5. Trade mix.** 99.6% of trades are regular hours. About 40% are odd lots (under 100 shares), and about 29% are intermarket sweeps. Total IEX AAPL volume was 1.8M shares, a small slice of AAPL's total because IEX is one exchange out of many.

---

## 5. Step 1: environment. What's blocking, and options

**Needed from Prof. Lariviere / course staff** (none of these are in the repo or on this Mac):

| Item | Used for | Referenced in |
|---|---|---|
| OneTick **server** tarball `one_market_data_server_64_gcc4.8_Linux_x86_64.tar.gz` | Running the tick database | `server/readme.md` step 5 |
| OneTick **license** `onetickdb.zip` | Same | `server/readme.md` step 6 |
| OneTick **client** tarball `one_market_data_client_64_gcc4.8_Linux_x86_64.tar.gz` | Python queries; Strategy Studio's connection to OneTick | `client/Readme.md`, `strategystudio/README.md` |
| Strategy Studio **backtesting server** + **SDK** tarballs (3.4.0.0, ubuntu20 gcc940) | Running the backtest; building a strategy | `strategystudio/README.md` |
| Strategy Studio **license.txt** | Same | `strategystudio/README.md` |
| Access to the **OneTickSSTest** repo (UIUC GitLab) | A known-good test strategy that prints ticks | `strategystudio/README.md` step 1 |
| Password for `davidl.web.illinois.edu` downloads, including the Vagrant box `ubuntu_2004_for_ss_no_serial.box` | All of the above | `strategystudio/Vagrantfile` |
| Whether the licenses are tied to a hostname/machine, and whether running in Docker or the cloud is allowed | Choosing an environment | — |

**Environment options** (because this Mac is ARM and the software is x86):

1. **An x86 Linux machine** (lab machine, course server, or a teammate's Intel/AMD laptop running the course Vagrant setup unchanged). Most faithful to the original instructions. **Recommended if available.**
2. **Docker on this Mac with x86 emulation (Rosetta).** Tested: `docker run --platform linux/amd64 ubuntu:20.04 uname -m` prints `x86_64` on Ubuntu 20.04.6. The Docker VM has 7.6 GB RAM and 12 CPUs. *Not yet tested with the real OneTick or Strategy Studio binaries.* Emulation is slower, and licensing may not allow it.
3. **A cloud x86 VM.** Works technically, but needs permission to put licensed software and IEX data on it.

Also on the Strategy Studio side (station three, Asher's area): `strategystudio/Vagrantfile` lines 27–30 copy your personal `~/.ssh/id_rsa` **private key** into the VM. Remove those lines, or use a throwaway key, before running it.

---

## 6. Step 3 plan: loading into OneTick (to do once the environment exists)

Things already found that will need attention:

1. **The format file only defines trades.** `server/dataloaders/generic` defines tick type `T`. The `PRL` section is commented out, and even its draft is wrong: it looks for `PRL` in column 3, but tick type is column 4. A PRL section needs writing against OneTick's PRL schema docs (fields like price, size, buy/sell flag, record type). This is Asher's area. It's left until the OneTick docs are in hand, rather than guessed.
2. **Which timestamp becomes the tick time.** `format.cfg` uses `time_index=0` (Packet Capture Time). See observation O1 in §4: capture time runs ~37 s ahead of IEX's own clock in this file. Using column 3 (IEX event time) or column 1 (send time) instead is probably more correct. Decide before loading.
3. **Loader command** (from `server/dataloaders/README.md`, adjusted to our file names):
   ```bash
   export ONE_TICK_CONFIG=$INSTALL_DIR/client_data/config/one_tick_config.txt
   $INSTALL_DIR/one_market_data/one_tick/bin/ascii_loader_daily.exe -dbname IEX -datadate 20261103 \
       -format <format.cfg> -files 20261103_trd.csv   # and the _prl file
   ```
   That README's example file name (`IEX_20231002_trd.csv`) doesn't match the real one (`20231002_trd.csv`).
4. **Query back:** `client/OMD/queries/test.py` queries a weekend (2024-10-05/06). To test our load it needs a one-line date change to 2026-11-03 (Will's file; minimal change only, noted here when made).
5. **The database locator** must define `IEX` with `TICK_TIMESTAMP_TYPE="NANOS"` (template in `server/readme.md`).

## 7. Step 4 plan: Strategy Studio replay

- `backtester_config.txt` already says `BACKTEST_SOURCE=OneTick`, `ONE_TICK_TABLE_NAME=IEX`, `ONE_TICK_TICK_TYPES=T,PRL`. Its `ONE_TICK_CONFIG_DIR` points at `/home/vagrant/oneTickClient/...`, which needs updating if we're not using the Vagrant layout.
- `strategystudio/db/reference.db` has **0 rows** in `InstrumentMaster`. It's unknown whether Strategy Studio needs AAPL defined there; check when the backtest runs.
- Use the OneTickSSTest strategy (prints ticks) to prove replay, not `OrderBookDepthAnalysis` (non-functional; Xinning's area).

---

## 8. Process log (chronological)

**2026-11-10**

1. Reviewed the repo (code review summarized in the session; issues in `KNOWN_ISSUES.md`). Found no build system; the IEX parser is the only path that reaches Strategy Studio.
2. Checked the machine: arm64 Mac, 25 GB free, no Vagrant/VirtualBox, Docker present. Searched for professor-provided files: none.
3. Checked the data file's first bytes: pcapng, not pcap.
4. Created local branch `setup/iex-single-day-run`.
5. *(Course correction.)* Started making broader parser changes (a Makefile, a configurable logger path, the split parser). Asher clarified that parser changes belong to Evan and only the smallest unblocking fixes are allowed, so all of that was reverted (`git checkout`), leaving only the two fixes in §3.
6. Build: hit Error 1 (`/vagrant` include) → minimal include-path fix → builds with `g++`.
7. Smoke test: hit Error 2 (macOS tcpdump outputs pcapng) → `brew install tcpdump` → classic pcap → parser runs.
8. Smoke-test output had Error 3 (missing Message ID column) → minimal 3-line fix → columns match the header and the 2023 sample.
9. Tested x86 emulation: `docker run --platform linux/amd64 ubuntu:20.04 uname -m` → `x86_64`.
10. Full-day AAPL parse: 2 min 12 s, exit 0. Validated with the check script (§3.4). Noted observations O1–O5.
11. Wrote `KNOWN_ISSUES.md` (hand-off list for Evan, Will and Xinning) and this file.

**Next:** get the materials in §5 → choose an environment → write the PRL section of the loader format and set `time_index` (§6) → load → query back → Strategy Studio replay.

---

## 7. Lightweight backtester (2026-11-18) — W2, unblocked path

Since Strategy Studio needs a custom vendor-compiled OneTick adapter (per Prof.
Lariviere) and OneTick access is queued, we built a standalone Python backtester
so the pipeline produces results **without** OneTick or SS. See `backtester/README.md`
and `docs/superpowers/specs/2026-11-17-lightweight-backtester-design.md`.

- **Pipeline now:** parsed CSV → `backtester/` → P&L / inventory / chart.
- **First run** (IEX AAPL, 2026-11-03, 10:00–11:00 ET, Xinning's W1 strategy):
  −$135 P&L, 10 fills, halted correctly on the −$25 risk limit. The loss is
  adverse selection under a naive trade-through fill model (no queue position) plus
  a stuck long that rode to the shutdown flatten. Findings, not a failure.
- **16 unit tests pass** (`backtester/tests/`).

### Text-tick converter (`tools/csv_to_text_tick.py`)
Converts our parsed CSVs into Strategy Studio text-tick format (`T` and `P` ticks),
so the OneTick→FIFO→SS stretch path can feed SS later. Output is **byte-identical**
to the FIN556 group_01 parser on the Nov 3 data (75,546 book + 37,651 trade ticks,
monotonic by Message ID). Tested in `tools/test_converter.py`.

### Live SS feed replay + lossless validation (`tools/ss_feed_demo.py`)
Proves the integration seam — feeding Strategy Studio without the vendor adapter —
actually works, and that the data is faithful through it. The producer streams our
text-tick feed over a real named FIFO; an independent consumer (`text_tick_reader.py`,
`DepthUpdateByPrice` semantics) rebuilds the L2 book from the wire bytes only; and
the replayed book is reconciled against a source book built straight from the CSVs.

- **IEX AAPL 2026-11-03 (full day):** 113,197 ticks streamed, **151/151 checkpoints
  match, 0 mismatches, order preserved, final book identical.**
- The consumer never reads the CSVs, so a match = the text-tick format is lossless
  end to end. Plot: `tools/results/ss_feed_replay_AAPL_20261103.png`.
- **Forward-compatible with W3:** when OneTick access lands, only the producer
  changes (query OneTick → text-tick); the consumer + this harness become the
  acceptance test for the OneTick load path.
- Design: `docs/superpowers/specs/2026-11-18-ss-feed-replay-design.md`. See
  `tools/README.md`. 11 tests in `tools/tests/`.

**Still open (W2):** fill-model pairing session with Xinning (queue position);
OneTick load/query-back (W3, gated on access).
