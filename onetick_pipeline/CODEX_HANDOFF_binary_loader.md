## Codex update — supersedes the blocker below

Fixed in pipeline/binary_db_loader.cpp. SDK OneTickArchiveLoader.h lines 55 and 372 require loader->all_ticks_submitted() BEFORE delete. timeval_t third argument is residual picoseconds, use (ns % 1000)*1000. Verified on VM inside NASDAQ-20250428-AAPL-x28na7n1 with fixed.cpp and ./fixed. 103 T records committed to archive/20250428. check103 has one header and 103 rows from tickdb_query, first timestamp 20250428080003.709218314. ticks_small.bin contains 103 full 251-byte records and 47 trailing bytes, so for strict stream use head -c 25853. Never run full load in that sample directory.
Local output/market-binary.pyz is a separate candidate built with build_market.build. It streams stdin, rejects truncation, and passes run --binary-load through with cache checks. Parser intermediates still CSV. Full packaged verification of levels, native snapshots and backtest pending. Do not assume VM market.pyz has these fixes.

# Handoff: OneTick binary loader ("skip ASCII") — FIN556 group_02

**Written:** 2025-12-20 by Claude (Opus) for the next agent (Codex).
**Goal (from Prof. Lariviere, verbatim intent):** he saw our NASDAQ path still
stringifies to ASCII before OneTick and said *"if it's doing ascii anyway we can
do better / I was hoping to entirely skip that part."* Asher told me: **"finish
it out… at the end it should work exactly how he wants it and be embedded into
one command."** So: load the OneTick DB **directly from packed binary structs via
the OneTick C++ loader SDK — no CSV, no `ascii_loader_daily` stringify — wired
into the single `market.pyz run` command, and the pipeline's strict `verify()`
(byte-exact query round-trip) + backtest must still pass.**

Standing rules: **do NOT git commit** (Asher commits). **Do NOT message the prof**
(Claude only drafts; Asher sends). Keep VM storage minimal. Treat Asher's
personal info as private.

---

## STATUS: ~85%. Binary load into OneTick WORKS. One blocker remains.

**PROVEN working on the VM:**
- `binary_db_loader.cpp` compiles against the OneTick SDK and runs.
- It submits ticks to OneTick with **zero ASCII** via `omd::ArchiveLoader` +
  `submit_tick_descriptor` / `submit_tick`. Printed: `binary-loaded 103 T + 0
  LEVELS + 0 BOOK ticks (no ascii)` with no errors.
- Field schema, `omd::OT_int64` typing, symbol-ticktype naming, Python→binary
  serialization, and the full `session.py --binary-load` integration are all
  written and wired into `market.pyz`.

**THE BLOCKER (exact, ROOT-CAUSED via strace 2025-12-20):** the ticks are accepted
but land in `archive/<date>.tmp/data_unassigned` and are then **discarded at
finalize** — strace shows the loader does `mkdir archive/<date>.tmp`, writes
`archive/<date>.tmp/data_unassigned`, then on `delete loader` does
`rmdir(archive/<date>.tmp)` WITHOUT ever renaming it to the final `archive/<date>`
partition. So only `locks/<date>.lock` survives, and `tickdb_query PASSTHROUGH;T`
on `NASDAQ::AAPL` returns `DATA_QUALITY_CHANGE:...NASDAQ::AAPL-T,MISSING`.
The loader's full log (22 lines) shows NO error — it reads the DB config cleanly
(`<DB ID="NASDAQ" SYMBOLOGY="NASDAQ" TICK_TIMESTAMP_TYPE="NANOS"><LOCATIONS><LOCATION
ACCESS_METHOD="file" LOCATION=".../archive" .../></LOCATIONS></DB>`, exactly one
file location) and silently drops the ticks.

**`data_unassigned` is the key term:** the ticks were never ASSIGNED to the AAPL
symbol partition, so finalize had nothing to commit and rolled back the temp dir.
This happens with BOTH ArchiveLoader constructors (file-based AND context/db). The
counts the loader prints are just `fread` iterations, not committed ticks.

**Most likely causes of "unassigned" to chase next (ranked):**
1. **TIMESTAMP precision / timeval.** DB is `TICK_TIMESTAMP_TYPE="NANOS"` but
   `submit_tick` is called with `omd::timeval_t(sec, usec)` (microseconds). If the
   loader can't place the tick on the `-date 20250428` partition (date/timezone
   mismatch, or needs nanosecond timeval), it goes unassigned. CHECK: is there a
   nanosecond timeval ctor (`omd::timeval_t` with an nsec field, or an
   `omd::OT_time_nsec`/`nsectime` overload of `submit_tick`)? Verify the tick's
   resolved date == 20250428 in the loader's timezone (locator/config TZ).
2. **Symbol must be declared/opened before submit.** Maybe the loader needs the
   symbol registered (a `submit_symbol`-type call, or symbols pre-listed) so it can
   create the per-symbol partition. "unassigned" strongly implies the symbol→file
   mapping was never created.
3. **Ticktype mismatch.** The descriptor NAME ("T") must match a ticktype the DB
   recognizes for assignment. Confirm the DB/format declares ticktypes and that
   "AAPL-T" resolves (SYMBOLOGY="NASDAQ").

**DEFINITIVE next step (do this first):** `strace -f -e trace=rename,mkdir,openat`
a WORKING `ascii_loader_daily` run on the same day/symbol (run the normal ASCII
pipeline: `market.pyz 20250428 AAPL --exchange NASDAQ` with NO --binary-load, in a
fresh dir). Watch how it turns `archive/<date>.tmp/data_unassigned` into the final
`archive/<date>/...` per-symbol partition (the rename + any assignment-pass files
it writes to the `sorted` dir). The ONE step ascii_loader does that our loader
doesn't = the fix. ascii_loader uses this same ArchiveLoader internally, so the
call sequence is copyable.

---

## Loader-API facts learned the hard way (don't re-derive these)

OneTick SDK headers: `$OT/include/client_lib/` where
`OT=/onetick/Linux64bit/one_market_data/one_tick`. Umbrella include
`client_lib/onetick.h`. Link ONE lib: `-lonetick` (`$OT/bin/libonetick.so`).

1. **Must create `omd::OneTickLib one_tick_app(NULL);` BEFORE any loader** (NULL =
   use `ONE_TICK_CONFIG`). Else runtime abort.
2. **64-bit integer fields** in the tick struct must be typed `omd::OT_int64`
   (auto-detects to `TYPE_INT64`). Native `long`/`int64_t` → undefined template
   → **link error** `add_field_with_type_detection<long>`. The detection
   template is specialized only for `omd::OT_int64`, `omd::OT_uint64`,
   `omd::OT_time_nsec`(→TYPE_TIME_NSEC64), `omd::OT_time_msec`, `int`
   (TYPE_INT32), `double`, `char*`/`char[]` (TYPE_STRING), `omd::VarString`.
   (Specializations: `$OT/include/client_lib/OneTickTickDescriptor.h` ~L384-464.)
3. `TICK_DESCRIPTOR_ADD_FIELD_WITH_TYPE` is **only** for time types
   (`TYPE_TIME_*`, `TYPE_MSEC_DAY_OFFSET`). Using it for `TYPE_INT64` → runtime
   abort. Use plain `TICK_DESCRIPTOR_ADD_FIELD` for everything else.
4. **Full symbol passed to `submit_tick` must be `"<symbol>-<ticktype>"`**, e.g.
   `AAPL-T`, `AAPL-NASDAQ_LEVELS`, `AAPL-PRL`. Just `AAPL` → warning "Full symbol
   'AAPL' misses the ticktype… Symbol will not be loaded." The ticktype suffix
   (not the descriptor name) is what `PASSTHROUGH;<type>` filters on. Query key
   is `NASDAQ::AAPL` (DB::symbol) with chain `PASSTHROUGH;T`.
5. `TickDumpWriter` (tried first) writes the **RAW tier** only
   (`archive/raw/NASDAQ.MAIN.<date>`), NOT the queryable archive → query MISSING.
   It also requires a DB `<RAW_DATA><RAW_DB><LOCATIONS><LOCATION MOUNT=...>` block
   in the locator and a non-empty mount. **Abandoned — wrong tool.**
6. `ArchiveLoader` constructors (`$OT/include/client_lib/OneTickArchiveLoader.h`):
   - L408 **file-based**: `ArchiveLoader(char const *file_db_dir_name, char const
     *sorted_file_dir_name, int date, int max_ticks_in_batch=5000000, int
     max_lifetime_hhmmss_for_tmpfiles=60000, int max_expected_symbols=-1, bool
     quiet=false)`. ← currently used. Writes files to `file_db_dir_name`, but in
     my runs produced **no data** (only the lock). Does NOT register with a
     context/DB (see next).
   - L413/L420 **context/db** (`ArchiveLoader(int date, char const *context,
     char const *db, TuningParams const*, bool append=false, bool quiet=false)`):
     doc says *"initializes the loader for accelerator database"* — registered the
     symbol (query knew `NASDAQ::AAPL-T`) but still **MISSING** (also no flush).
   - `store_initialization_info(context, db, date, ...)` (L527) is **PRIVATE** —
     cannot call it to register a file-based archive. (It's what the context/db
     ctor calls internally.)
   - API: `auto h = loader->submit_tick_descriptor(tdForStruct);` (template, auto
     size), `loader->submit_tick("AAPL-T", h, omd::timeval_t(sec,usec), &struct);`
     L371 comment: *"The loader finalizes the archive."* (destructor). No public
     `flush`/`finalize`/`commit` method exists (only `set_logging_callback`,
     `submit_delete`, `submit_update`, private `store_initialization_info`).

**PROVEN build recipe** (compile direct with absolute `$OT` paths; the shipped
Makefiles use in-tree relative `-I`):
```
OT=/onetick/Linux64bit/one_market_data/one_tick
g++ -m64 -fPIC -std=c++11 -O2 -D_REENTRANT -D_POSIX_PTHREAD_SEMANTICS \
  -D__USE_XOPEN2K8 -I$OT/include -I$OT/gen_src/cpp_include/client_lib -I. \
  binary_db_loader.cpp -L$OT/bin -lonetick -lpthread -ldl -lrt \
  -Wl,-rpath,$OT/bin -o binary_db_loader.exe
```
**Run recipe** (license group + config needed every shell):
```
sg onetick -c "export ONE_TICK_CONFIG=$PWD/one_tick_config.txt; ./binary_db_loader.exe \
  -date 20250428 -context DEFAULT -dbname NASDAQ -archive $PWD/archive \
  -sorted $PWD/sorted -levels NASDAQ_LEVELS -symbol AAPL -input ticks.bin"
```
**Query-back recipe** (what verify uses):
```
printf 'NASDAQ::AAPL\n' > symbols; printf 'PASSTHROUGH;T events\n' > chain
sg onetick -c "export ONE_TICK_CONFIG=$PWD/one_tick_config.txt; \
  $OT/bin/tickdb_query.exe -context DEFAULT -symbols symbols -aggrs chain \
  -s 20250428000000 -e 20250429000000 -timezone UTC -readable_time"
```

---

## NEXT STEPS to unblock (ranked; this is the whole ballgame)

**1. (RECOMMENDED) Find why ArchiveLoader doesn't flush, by observing ascii_loader.**
   `ascii_loader_daily.exe` DOES write the queryable archive — it almost
   certainly uses this same `ArchiveLoader`. On the VM, run a tiny ascii load and
   `strace -f -e trace=open,openat,write,rename ascii_loader_daily.exe ...` (or
   `ltrace`) to see the exact dir layout + file renames it performs into
   `work/archive`, and whether it calls an extra step. Then replicate the missing
   call/sequence. Also try: `ltrace -e 'store_initialization_info+submit*'` is not
   possible (private), but strace of the file writes will reveal the real archive
   subdir structure (the query expects files under `archive/<something>`), which
   our loader isn't producing.

**2. Try the MEMORY loader (`omd::MemoryLoader`, `OneTickMemoryLoader.h`).** It was
   PROVEN in a prior session to write a **queryable** mmap DB (see memory note
   `onetick-binary-loader.md`). The per-run session archive is ephemeral anyway
   (fresh tempdir each `market.pyz run`), so a memory-tier load that's queryable
   for the run's duration satisfies verify+backtest. Needs the DB's
   `MEMORY_DB_DIR` configured (locator or `-memorydbdir`) and the query to read
   the memory tier via the same DEFAULT context. Same `submit_tick_descriptor` /
   `submit_tick("AAPL-T",...)` API. This is the **highest-probability success**
   because queryability was already demonstrated.

**3. Re-examine the file-based ArchiveLoader flush.** Capture FULL stderr (OneTick
   prints INFO logs) — not `tail -8` — grep for `Created|wrote|written|archive|
   flush|ERROR|rename`. Try `append_mode` variants, try constructing with a
   `TuningParams`, and verify the destructor actually runs (it does — the success
   fprintf after `delete loader` printed). Check if data lands in a date-partition
   subdir under `-archive` with a different name.

Whatever makes the query return the real row count instead of MISSING is the fix.
Then run the FULL pipeline (step below) and confirm strict `verify()` passes.

---

## File locations

**Local (Asher's Mac), pipeline dir** `~/Documents/ChatGPT/IE 421/pipeline/`:
- `binary_db_loader.cpp` — the loader (durable copy; same as gist).
- `session.py` — per-day runner. Added: `--binary-load` flag, `WIRE` struct fmt
  `'<Bqqqqdqii2s64s128s'` (251 bytes), `binary_load(work,raw,day,symbol,venue,env)`
  (compiles the loader on the VM, serializes `raw['trd']`/`raw['prl']`/
  `book.normalize(raw['prl'])` to `ticks.bin`, runs the exe). Load branch at the
  `if args.binary_load:` in `main()` replaces `feed.write`+`ascii_loader_daily`.
- `build_market.py` — bundles `binary_db_loader.cpp` into `market.pyz`.
- `market.py` — `run` subcommand loops via `iex_week.daily`; **`--binary-load` is
  NOT yet threaded through `run`/`iex_week.daily`** (TODO once per-day works). For
  now test the per-day path directly (falls through to `session.main()`):
  `python3 market.pyz 20250428 AAPL --exchange NASDAQ --binary-load`.

**VM** (`astew24@fin556btvmcli`, via Guacamole RDP only):
- Work/test dir: `/student_work/astew24/NASDAQ-20250428-AAPL-x28na7n1/` — has
  `binary_db_loader.exe`, `ticks.bin` (634MB, full day: ~2.4M recs), `ticks_small.bin`
  (first ~103 recs = trades only, fast test), `one_tick_config.txt`, `locator.server`
  (note: this copy got RAW_DATA/mount patches during TickDumpWriter trials, then
  stripped — if unsure, regenerate a clean dir via a fresh pipeline run),
  `archive/`, `sorted/`, `generic`, `format.cfg`, `symbols`, `chain`.
- `market.pyz` at `/student_work/astew24/market.pyz`.
- `$OT = /onetick/Linux64bit/one_market_data/one_tick`.
- `/student_work` = NFS 28T, ~674G free (the file-manager "2.0 GiB" is `/home`, a
  DIFFERENT fs — ignore it).

**Gist conduit** (pre-approved for Claude's own non-sensitive files; delete after;
NEVER put OneTick vendor source in a gist):
- cpp: `https://gist.github.com/ast3wart/339492b0bc351dd77f6ba615000248f8`
  (`gh gist edit <id> binary_db_loader.cpp`; curl raw with `?v=$(date +%s)` to
  defeat stale cache).
- market.pyz: base64 → gist `dc4f3f23449f5554ca9af2e6b52c9ffc` → curl | base64 -d.

---

## VM access reality
- ONLY reachable via Claude-in-Chrome driving Guacamole RDP at
  `https://vpn2.fintech.illinois.edu/guacamole/#/client/MzYAYwBteXNxbA` (tabId
  changes per session — call `tabs_context_mcp`). Reading the terminal = screenshots
  (it's a canvas). Connection drops ~every minute — just re-navigate. A FULL drop
  → Microsoft SSO login → **Asher must re-login** (Claude cannot enter credentials).
- License needs `sg onetick -c "..."` (or `newgrp onetick`) per shell; without it
  `license.dat` is unreadable (NFS root-squash). `session.main()` auto re-execs
  under `sg onetick`.
- Run long jobs with `nohup ... &` + a watcher appending a DONE marker to the log,
  then tail — so drops don't kill them.

---

## Schema / field mapping (the DB contract verify() enforces)

`server/dataloaders/generic` + `book.py SCHEMA` + `vm.py EXTRA/schema()` define 3
tick types the archive must contain; `vm.decode()` reconstructs rows and
`session.verify()` compares **byte-exact** to the parser rows, plus a 300-bucket
`OB_SNAPSHOT_FLAT` book check.

Wire record (`session.py WIRE`, packed LE, 251 bytes):
`rectype(B) cap_ns send_ns msg_id raw_ns(q) price(d) size(q) event_flag buy_sell_flag(i) record_type(2s) trade_id(64s) sale_flags(128s)`

- **T** (trades, rectype 0): fields `CAP_NS,SEND_NS,RAW_NS,MESSAGE_ID`(OT_int64),
  `PRICE`(double),`SIZE`(OT_int64),`TRADE_ID`(char[64]),`SALE_FLAGS`(char[128]).
  From CSV trd row: cap=col0,send=col1,msgid=col2,raw=col3,size=col6,price=col7,
  trade_id=col8,sale_flags=col9. decode reads CAP_NS/SEND_NS/RAW_NS/MESSAGE_ID/
  PRICE/SIZE/TRADE_ID/SALE_FLAGS + validates TIMESTAMP==CAP_NS (set via submit_tick
  timeval). It does NOT read COLLECTION_TIME/SEND_TIME, so those nsectime fields
  are intentionally omitted from the struct.
- **<VENUE>_LEVELS** (prl, rectype 1): `CAP_NS,SEND_NS,RAW_NS,MESSAGE_ID`(OT_int64),
  `PRICE`(double),`SIZE`(OT_int64),`RECORD_TYPE`(char[1]),`EVENT_FLAG,BUY_SELL_FLAG,
  TICK_STATUS`(int32). CSV prl row: price=col6,size=col7,rectype=col8,flag=col9,
  ask(buy_sell)=col10.
- **PRL** order-book state type (book, rectype 2): `PRICE`(double),`SIZE`(int32),
  `RECORD_TYPE`(char[1]),`BUY_SELL_FLAG,TICK_STATUS`(int32) +
  `set_state_key_fields({"PRICE","BUY_SELL_FLAG"})`. From `book.normalize(raw['prl'])`
  (R=add/Z=delete). Queried via `OB_SNAPSHOT_FLAT(MAX_LEVELS=1,...);PRL`.

TIMESTAMP for every tick = `submit_tick`'s `omd::timeval_t(cap_ns/1e9, (cap_ns%1e9)/1000)`.

---

## Full pipeline test (once query returns real rows)
```
# on VM, after rebuilding/transferring market.pyz:
nohup sg onetick -c "cd /student_work/astew24 && python3 market.pyz 20250428 AAPL \
  --exchange NASDAQ --binary-load" > run_binary.log 2>&1 &
# then tail run_binary.log for: 2/4 Loading, 3/4 Checking (verify), 4/4 Backtesting,
# and a final 'Verified N rows and M book snapshots'. verify() raising
# 'OneTick <kind> differs from parser' = a schema/field-order mismatch to fix.
```
Baseline reference (ascii path, same day) for sanity: NASDAQ AAPL 20250428 loads &
verifies, backtest runs two engines (baseline / profit_target). Match that.

After per-day `--binary-load` passes: thread `--binary-load` through
`market.py run` → `iex_week.daily` so the ONE command
`market.pyz run --timeline 20250428 --tickers AAPL --venue NASDAQ --binary-load`
does it end-to-end. THEN it's "exactly how he wants it, one command."

Memory notes to read: `onetick-binary-loader.md`, `unified-run-command.md`,
`onetick-persistent-db.md` in
`~/.claude/projects/-Users-asherst3w-Documents-group-02-project-fork/memory/`.
