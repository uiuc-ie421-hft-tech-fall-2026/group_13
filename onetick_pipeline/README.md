# IE 421 Group 13 · IEX pipeline

## Market Lab · IEX and NASDAQ

Run `python3 -B pipeline/build_session.py` on the Mac and upload `output/market-lab.pyz` to the VM home directory. Job files go under /student_work/<login>. Use a shell with the onetick group active. The new bundle contains the earlier IEX workflow. No existing archive needs to move.

```bash
python3 ~/market-lab.pyz compare 20250430 AAPL
python3 ~/market-lab.pyz view 20250430 AAPL --exchange NASDAQ
python3 ~/market-lab.pyz 20250430 AAPL --exchange NASDAQ
python3 ~/market-lab.pyz week 20250428 AAPL --exchange NASDAQ
```

* **compare** pairs the original W3 strategies on one symbol, date and 10–11 am Eastern window, writes comparison.csv and prints both results. It reuses the most recent matching successful run for each venue, processing any missing venues in sequence. The comparison folder contains each new job's log, including any verification retry command. For NASDAQ the log is NASDAQ-YYYYMMDD.log.
* **view** opens verified sessions for one exchange in the selected week. Use the printed URL in the VM browser. Leave out --exchange to select IEX.
* **date and symbol alone** always create a new dedicated archive. After a successful load a failed verification can be retried with --resume and the session directory. Keep the exchange argument.
* **week** tries each weekday for the selected exchange. Exact partial totals are reported on missing days. The supplied NASDAQ VM listing ends April 30, so May 1 and 2 may be unavailable. For five earlier weekdays try April 21–25 if the files are present.

### Feed handling and verification

The NASDAQ adapter reads the VM's ny4-xnas-tvitch-a-YYYYMMDDTHHMMSS.pcap.zst files under /db_pcaps/xnas_pcaps/YYYYMMDD directly via libzstd. It selects 03:00 through the 11:00 ET part inclusive with daylight saving conversion. The prior session's late files in that UTC directory are excluded. The first file and parts from 09:30 through 11:00 are required. Missing messages, mixed sessions, malformed feed packets, unknown references, broken trades and other reported integrity failures stop loading. Check captures.txt and parser.log. --pcap accepts a matching directory or a single complete session file.

The job retains the original PR 37 native_trd.csv and native_prl.csv. Evan's parser reconstructs displayed price levels from individual orders. The adapter stores printable trades including crosses and all price updates. Nonprintable executions still reduce displayed size. ITCH nanoseconds after Eastern midnight are converted to epoch nanoseconds and checked against the parser. The canonical event ID is twice the Mold sequence, plus one for a completed level update. This orders a trade before its corresponding level update and the old price before the new one on replaces. NASDAQ uses a private NASDAQ database and NASDAQ_LEVELS tick type. Original IEX results have no exchange tag and are only eligible for IEX.

Validation checks normalized fields after query-back and compares the native OneTick book with reconstruction from the normalized levels. The same W3 model requires cent-aligned displayed prices. Compare only the matched simulation window. Feed coverage outside that hour differs, and these are independent venue simulations.

### CME parser sample

For a known SecurityID, use one dated feed-A capture. Supply the correct instrument number instead of the shell variable below. Alternatively specify a symbol with --secdef and the matching instrument definition file.

```bash
python3 ~/market-lab.pyz 20250430 "$SECURITY_ID" --exchange CME --pcap /db_pcaps/glbx_pcaps/20250430/dc3-glbx-a-20250430T140000.pcap.zst
```

CME writes native trade and depth CSVs only. Futures need the correct session book state, ranked-level updates, display factors, tick values and contract sizing before the equity backtester can be used meaningfully. The sample does not run OneTick or report simulated equity P&L.

## Strategy lab and weekly backtests

Upload only `output/iex-lab.pyz` to your VM home directory. Run `python3 ~/iex-lab.pyz week 20250430 AAPL` and open the printed private URL in the VM browser. The date selects its Monday–Friday week. Leave the terminal open. The dashboard refreshes its session list every 12 seconds. Use `view` instead of `week` to reopen without starting jobs, or append `--no-ui` to a week command for a batch-only run.

The batch reuses the latest matching verified OneTick session per date and symbol and processes missing days sequentially. Each day starts flat. The week folder under /student_work/<login> contains logs for new sessions, daily.csv and summary.json for the original baseline and $5 strategy. Delta is target minus baseline after costs. A missing capture, holiday or failed check leaves a partial report. Rerunning the command retries missing sessions. To use new data for an already verified day, run a new single-day load first.

The chart streams historical W3 replay from hash-checked OneTick query exports. Set the target to zero to disable it. Run day or Run week applies settings to the selected session or all currently verified sessions. Run week again when more sessions arrive. Edits are temporary and never replace the original reports. The risk chart and arrow use the loss-rule valuation. The arrow compares against 30 seconds earlier. Toggle the midpoint overlay to compare the selected strategy’s accounting marks. Red intervals indicate a displayed spread above five cents. Hover for quotes and valuation details. The daily table still uses final midpoint net including any residual inventory. The exit panel reconciles the trigger estimate against later simulated fills at order limits, with trade print prices shown separately. Target detection uses the engine's estimated liquidation value after fees. No brokerage connection or live feed.

For a local test use `python3 output/iex-lab.pyz preview output/verified-iex-20261103.zip`. Rebuild both zipapps via `python3 -B pipeline/build_session.py`.

## FIN556 VM · select the date and ticker

Build with `python3 -B pipeline/build_session.py` from the Mac workspace. Set `IE421_REPO` if the group source checkout is outside ~/Documents/group_02_project-fork. Upload the small `output/iex-session.pyz` to the VM home directory once. In a VM terminal run

```bash
python3 ~/iex-session.pyz 20250430 AAPL
```

Replace either argument for another session. Dates accept YYYYMMDD or YYYY-MM-DD. By default the job opens `/md/iex_pcaps/data_feeds_DATE_DATE_IEXTP1_DEEP1.0.pcap.gz` in place. Use `--pcap /path/to/file.pcap.gz` for a different DEEP filename. The date must agree with the records. Requires Linux Python 3.10+, Eastern timezone data, a C++17 compiler, gzip, tcpdump for nonclassic captures, and the lab OneTick CLI and license. If membership is stale the runner tries sg onetick once.

Each load uses a fresh private folder under `/student_work/<login>`. The job compiles the team's multithreaded parser, streams the full capture with a single ticker filter, writes a private IEX locator and loads trades, levels and native PRL into a new archive. The DEFAULT query reads that archive. No shared locator changes or server restart. Each new run consumes storage for the filtered CSVs, archive and results.

The job checks all queried fields and row counts against the parser. It independently reconstructs the top of book for comparison with native one-second snapshots from 10:00 to 10:05 ET on the capture clock. Both W3 engines replay the queried records in exchange timestamp and message ID order with earlier events for warmup, quoting from 10:00 ET, stopping at 10:59:30 and finishing at 11:00. DST conversion follows America/New_York. This requires a liquid symbol with trades, both sides throughout the book check and positive cent-aligned levels. Missing coverage or failed validation stops the job.

Look in the printed `verified-*` folder for `SUCCESS.json`, compressed query rows and `reports/{baseline,profit_target}/` with fills, orders, inventory, simulated net P&L and final inventory. A nonzero final inventory means the position was still open. If loading succeeded but verification failed, rerun the printed command with `--resume /student_work/<login>/<job>` to query the same archive without loading twice.

## Mac and Unreal · recorded November session

This runner targets the IEX DEEP capture for November 3, 2026. Counts, timestamps, parser lesson IDs and game decisions are specific to this recording. Run commands from the IE 421 workspace. Use Python 3.10+, a C++17 compiler and tcpdump on macOS. The CLI can also run on Linux with these dependencies and the same source trees. No Unreal Editor is needed to generate data.

## OneTick launchers

Close TapeDeck before rebuilding. Both launchers install changed JSON only after validation. Open the demo again to see updates. Each run prints its own output directory.

* **Replay Saved OneTick.command** runs entirely on the Mac from output/verified-iex-20261103.zip, the export validated on December 18. It does not require the VPN or refresh the database.
* **Refresh OneTick.command** requests a new read of the existing private IEX archive. Open the FIN556 terminal in Guacamole first. The launcher prints and copies a command block to the Mac clipboard. Paste that block into the VM terminal and press Return. Keep the Mac Terminal window open. The block runs fin556-time.pyz verify in a private directory under /student_work/astew24. It tries Guacamole's redirected Download folder. If that drive is unavailable, double-click the named shortcut in Guacamole's home file browser. The Mac waits up to 15 minutes for the exact filename in ~/Downloads. Keep the original filename and ZIP. If the browser blocks the automatic transfer, use the job directory printed by the VM to locate verified-iex.zip and save it under the requested filename.
* **Run AAPL Pipeline.command** remains the independent local PCAP and SQLite run.

The fresh path checks the export time with two minutes of clock tolerance, the private DEFAULT context, symbol, full-day data and native snapshot count. A stale or incorrect file stops the run. The saved path stays pinned to the earlier verified session. Neither launcher loads or modifies the VM archive. Both use the original full-day CSVs for comparison by default. To also reparse the original capture, append --pcap and its path when launching from Terminal.

Guacamole reference [file transfer and drive redirection](https://guacamole.apache.org/doc/gug/using-guacamole.html).

## Local run

Double-click **Run AAPL Pipeline.command** to stream the capture from ~/Documents/IEX_DATA through the team's C++ parser. It checks the full session, runs the local database and backtests, then installs changed data in the source project's Content/Tape folder. Close the demo first. This command never connects to FIN556. For a staged run without touching Unreal use either command below.

```bash
python3 -B pipeline/run.py --pcap "$HOME/Documents/IEX_DATA/data_feeds_20261103_20261103_IEXTP1_DEEP1.0.pcap"
python3 -B pipeline/run.py
```

The second command starts with the group's full-day CSVs. Pass --csv DIRECTORY for another copy of those files. The runner accepts .csv or .csv.gz and rejects missing or partial sessions. Defaults are ~/Documents/group_02_project-fork and ./AAPL Tape Replay. Override with --repo and --unreal. The output directory is unique per run. Only runs with SUCCESS.json completed. The slowest stage evaluates 29,160 possible five-round decisions across five timelines.

* **SUCCESS.json** records input hashes, backend, snapshot coverage, P&L and differences from installed JSON.
* **events.sqlite** is a local copy of all original fields. The local stage reads both tables back in message order and checks every field before the engine can run.
* **AAPL.txt.gz** is the Strategy Studio text-tick input. Generating it does not launch Strategy Studio.
* **reports/** contains both hour-long W3 simulations, including orders, fills, inventory, P&L and summaries. Orders.json covers six size/model combinations.
* **Tape/** contains 19 generated JSON files. Use --install on any run to copy changed files after all checks pass. Existing changed files are backed up under prior/. Assets, unrelated tapes and packaged builds are untouched. Shipping a new app requires repackaging.
* **fin556.pyz** is a private Python ZIP application containing the day's data, loader format and query checks. Keep the bundle and outputs inside the course environment.

## FIN556 with Guacamole

The December 18 run used a licensed OneTick file archive at /student_work/astew24/archive on fin556btvmcli. The shared REMOTE IBM query checked connectivity. The actual IEX load and reads used the private DEFAULT locator. The original client needed the lab administrator to enable group read access on license.dat and license_repository/global. No license files were copied. Keep the data and temporary files under student_work.

The archive already exists. To verify it again without reloading, use a fresh output directory on the VM. The original VM bundle required fix_time.py to generate fin556-time.pyz. Newly built bundles include the readable UTC timestamp fix in vm.py.

```bash
(
set -e
cd /student_work/astew24
export TMPDIR="$PWD"
export ONE_TICK_CONFIG="$PWD/config/one_tick_config.txt"
bundle="$PWD/fin556-time.pyz"
cd "$(mktemp -d "$PWD/verify-XXXXXXXX")"
pwd
python3 "$bundle" verify --context DEFAULT
)
```

For a new approved private archive only, use a dedicated locator.server next to the private configuration. Set DB_LOCATOR.DEFAULT to that locator, register the empty archive with NANOS precision and a range covering the recording, and run `python3 fin556.pyz load --archive "$ARCHIVE" --context DEFAULT` once. After a successful load, retry queries only. The book subcommand checks the native book separately.

Only a successful verification creates verified-iex.zip. It refuses to replace an existing ZIP. Transfer it back from the VM into a fresh local directory, then run the following using its actual path.

```bash
python3 -B pipeline/run.py --return-zip "$HOME/Downloads/verified-iex.zip" --install
```

The Mac compares every returned event to the pinned source. The returned rows drive the exports. A ZIP is evidence from a trusted lab run, not a cryptographically signed attestation. The local SQL cross-check still runs independently.

## Optional single-command SSH mode

Only use this mode if the lab provides an SSH endpoint with SCP, a verified host key and working key-based access. The VM's internal address timed out from the Mac. This route has been tested with simulated commands only.

```bash
./Refresh\ OneTick.command --ssh "$FIN556_ALIAS"
```

The runner verifies the existing archive using the private DEFAULT configuration. It stages the bundle and results in a unique directory under /student_work/astew24 and uses it for temporary files. An SSH failure stops the run. SSH mode does not require the Guacamole clipboard or downloads folder.

## What the checks cover

* 37,651 trades, 75,546 level updates, 1,814,925 shares and a full-day VWAP of 330.523611. Each stream must match the repository's day exactly.
* The Parser clip uses capture time. Its local IDs are the day's IDs minus 55,399,870 to match the original packet slice. The canyon and W3 simulations use exchange time. No timestamps are shifted.
* The VM loader submits T, IEX_LEVELS and native PRL in one invocation. Original IEX_LEVELS rows preserve raw flags and timestamps. The native book starts empty with one Z. A per-price deletion is an R with size zero. The feed's batch flag is preserved in IEX_LEVELS. Native PRL is checked at second boundaries, without claiming intra-batch equivalence.
* The native check requires 300 or 301 consecutive one-second buckets within 10:00–10:05 ET, matching the best bid and ask prices and sizes. SQLite independently checks 301 snapshots. Any VM output format mismatch, missing bucket, wrong event or unexpected timestamp stops validation.
* The licensed VM matched all 113,197 source events and 300 native snapshots using the private archive. The Guacamole file transfer was manual. Direct SSH remains untested. The local bridge tests simulate the CLI format. Run python3 -B -m unittest discover -s pipeline -v from this workspace.

Implementation references include the [OneTick data model](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/datamodeling.html), [ASCII loader](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/asciiloader.html), [query CLI](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/tickdb_query.html) and [native snapshot fields](https://docs.cloud.onetick.com/omd_docs/resources/docs_latest/docs/ep_guide/EP/OB_SNAPSHOT_FLAT.htm). The tested course VM build was 20220714120000.
