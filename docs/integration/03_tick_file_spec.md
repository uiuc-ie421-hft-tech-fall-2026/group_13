# Text Tick-File Output and Persistence Specification

**Status: PROVISIONAL**
**Date:** 2026-11-16
**Research branch:** `research/parser-integration-audit`
**Target revision:** `6a022284e97f70d5c82c2d5f6bb0dfa687faabc6`
**Reference revision:** [Group 01 at `e154644ada7d7068a8c5fc6fbe0aa92d19403c5a`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/tree/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a)
[Fall 2025 organization](https://github.com/uiuc-fin556-algo-market-micro-fall-2025)

The baseline observations describe the target revision above. See
[05_progress.md](./05_progress.md) for implementation and verification.

The migrated NASDAQ non-cross trade export uses the active T field positions.
CME template 46 uses the provisional PRL field positions, with the implied
indicator in `Flag` and the offer side in `ASK`. Both exports use numeric
epoch nanoseconds. Synthetic validation is complete. Loader validation
remains open.

## 1. Executive conclusion

The target repository contains two different ingestion routes:

1. **Native CME route:** raw CME PCAP is converted by OneTick's
   `pcap_decoder.exe` into OMD/MDP input and loaded by
   `cme_mdp_loader_daily.exe`. This route does **not** consume parser-generated
   CSV or text tick files.
2. **Generic ASCII route:** a comma-delimited text file is loaded by
   `ascii_loader_daily.exe` using `server/dataloaders/format.cfg` and the
   `server/dataloaders/generic` schema. The checked-in examples are CSV text,
   even though the loader is described as a text/CSV loader.

The generic route is the only downstream consumer of parser-generated text
that is evidenced in this repository. Existing files are structurally usable
for the checked-in **trade (`T`)** schema when their columns are aligned with
`format.cfg`; existing **PRL** output is not currently loadable because the
PRL block in `generic` is commented out. A `.csv` to `.txt` rename alone does
not change the delimiter, field positions, headers, timestamp semantics, or
loader configuration.

Compatibility with Strategy Studio is **not verified**. The repository has no
Strategy Studio importer, no successful end-to-end Strategy Studio load, and no
authoritative Strategy Studio schema file. The proposed output below is
therefore a compatibility-preserving extension of the target's existing
OneTick ASCII contract, not a claim about an external Strategy Studio format.

## 2. Actual downstream route and evidence

### 2.1 Generic text route

The checked-in instructions in
`server/dataloaders/README.md` prescribe:

```text
$INSTALL_DIR/one_market_data/one_tick/bin/ascii_loader_daily.exe \
  -dbname <db> -datadate <YYYYMMDD> \
  -format <format-file> -files <text-file>
```

The checked-in example invokes the same loader with:

```text
ascii_loader_daily.exe -dbname IEX -datadate 20231002 \
  -format /vagrant/dataloaders/format.cfg \
  -files /vagrant/dataloaders/example_data/IEX_20231002_trd.csv
```

The named `IEX_20231002_trd.csv` is absent from the current checkout, but
`20231002_trd.csv` and `20231002_prl.csv` are present and demonstrate the
same row shapes. This is documentation evidence, not a successful load
result.

`server/dataloaders/format.cfg` confirms:

| Setting | Value | Consequence |
|---|---:|---|
| `symbol_index` | `5` | Symbol must be the sixth zero-based field. |
| `time_index` | `0` | Collection time is the first field. |
| `config` | `/vagrant/dataloaders/generic` | The generic tick definitions are authoritative for this route. |
| `delimiter` | `,` | The file is comma-delimited. |
| `ignore_first_line` | `1` | Exactly one header line is expected/ignored. |
| `time_format_spec` | `%N` | The time fields are expected as nanosecond values. |
| `timezone` | `UTC` | Numeric epoch-nanosecond values are interpreted in UTC. |
| `stop_on_new_date` | `0` | A file is not required to stop at a date boundary by this setting. |

`server/dataloaders/generic` defines only the active `T` mapping:

```text
date 0 99999999
type T = ( value_eq 4 T )
field COLLECTION_TIME nsectime = ( get 0 )
field SEND_TIME       nsectime = ( get 1 )
field TRADE_ID        string[64] = ( get 8 )
field PRICE           double = ( if ( exists 7 ) ( get 7 ) ( nan ) )
field SIZE            long = ( get 6 )
```

Thus, the active trade contract is at least ten comma-separated fields:

```text
0 COLLECTION_TIME
1 SEND_TIME
2 MESSAGE_ID
3 RAW_TIMESTAMP
4 TICK_TYPE = T
5 SYMBOL
6 SIZE
7 PRICE
8 TRADE_ID
9 SALE_CONDITION
```

The PRL definition is commented out in the same file. The checked-in PRL
example has eleven fields, but the current generic loader has no active PRL
type definition to consume it.

### 2.2 Native CME route

`server/parsers/CME/process_and_load.sh`:

1. Finds raw PCAPs under `/vagrant/parsers/CME/Data`.
2. Runs `pcap_decoder.exe -packets_type udp`.
3. Gzips generated `.omd_pcap` files.
4. Writes a file list.
5. Runs `cme_mdp_loader_daily.exe` with `-input_format mdp3_pcap`,
   `-ir_files templates_FixBinary_v12.sbeir`, and the file list.

No parser-produced CSV or text file participates in this route. A future
text-output feature must not silently replace this native path; native CME
loading and generic ASCII loading require separate commands and validation.

### 2.3 Query/consumer evidence

`server/src/example.py` configures the OneTick Python API and demonstrates
queries with `tick_type='TRD'` and `tick_type='PRL'`. This proves the
post-load consumer expects OneTick tick types, but does not prove that a
particular external Strategy Studio importer accepts the same file.

## 3. Existing writers and persistence behavior

### 3.1 Universal parser writer

At the target revision, `server/parsers/universal/src/base/ParserBase.h` and
`ParserBase.cpp` define three `CSVBuilder` instances:

* full output: `output_file_`;
* PRL output: `prl_output_file`, default `results_PRL.csv`;
* TRD output: `trd_output_file`, default `results_TRD.csv`.

`CSVBuilder` opens each path with `std::ios::out | std::ios::trunc` in its
constructor and throws if the file cannot be opened. It writes comma-separated
fields followed by `\n`; it does not quote fields containing commas, escape
values, create parent directories, write atomically, or report a row count.

`ParserBase::write_header` writes:

```text
PRL: Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,
    Symbol,Price,Size,Record Type,Flag,ASK
TRD: Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,
    Symbol,Size,Price,Trade ID,Sale Condition
```

The full writer uses either the caller-supplied custom header or a 15-field
default header. During `process_packets`, packet number and a formatted
capture timestamp are inserted before each parsed row. The full writer
therefore does not automatically produce the ten-field `T` contract.

The regular packet-processing path buffers rows by packet batch and writes
remaining rows at the end. The PRL/TRD helpers write directly when called by a
derived parser. There is no final record-count assertion and no atomic
temporary-file rename. A parse exception is logged and processing continues,
so a file can be successfully opened while being incomplete.

### 3.2 NASDAQ writer behavior

`server/parsers/universal/src/exchanges/nasdaq/NASDAQParser.cpp` supplies a
full-parser header with fields such as `pktSize`, `seqNum`, `msgType`,
`orderID`, `price`, and `volume`. Its `parse_payload` returns one decoded row,
while `parse_multimessage_payload` returns multiple rows. The runner in
`server/parsers/universal/main.cpp` calls:

```cpp
nasdaq_parser.process_packets(total_packets, batch_size,
                              start_packet, end_packet);
```

The default `multiMessage=false` is used. Therefore the current active runner
does not select NASDAQ's multimessage path, and its full output is not the
checked-in `T` or PRL schema.

The NASDAQ implementation contains field parsing but does not provide a
verified order-book-to-PRL or trade-to-TRD conversion. The earlier NASDAQ
analysis documents the lifecycle and output gaps.

### 3.3 CME writer behavior

The universal CME parser is unfinished and is not enabled in the runner. The
header-based CME parser writes a separate ten-column stream, but its schema
does not match `format.cfg`'s symbol-at-index-5 contract. The CME analysis
also found that the native loader route is separate from parser-generated
ASCII output.

## 4. Reference persistence implementations

Group 01's reference is useful for file naming and explicit output paths, but
not as proof of OneTick compatibility:

| Reference file and SHA | Observed behavior | Reuse decision |
|---|---|---|
| [`anton/src/ingest/nasdaq_ss_tick_builder.py`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/nasdaq_ss_tick_builder.py), `009134ac7a98cb12dd27814076d39c48fab0a910` | `argparse` default `tick_SYMBOL_YYYYMMDD.txt`; opens output with `csv.writer`, writes a header, and reports ticks written. | Reuse naming and count-reporting ideas, not its 12-column schema without an adapter. |
| [`anton/src/ingest/nasdaq_ss_trade_builder.py`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/nasdaq_ss_trade_builder.py), `6dfaf1f18eee1aa41134f1e50215791bdb9cf8d9` | `argparse` default `trade_SYMBOL_YYYYMMDD.txt`; writes a header and rows using `csv.writer`. | Reuse explicit output path and trade separation; align columns to target `T`. |
| [`anton/src/ingest/process_nasdaq.py`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/process_nasdaq.py), `7c71c1b5473f39a6184b2c552a76ef87d817af17` | Orchestrates stages, passes output paths, and stops on failed subprocesses. | Use the stage boundaries as a reference when failure propagation is needed. |
| [`anton/src/ingest/pcap_to_itch_converter.py`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/pcap_to_itch_converter.py), `f8e1dfb29a63f476c8b9d31f0b78388a33d680df` | Converts PCAP/MoldUDP64 to intermediate ITCH frames. | Input/framing prior art only; it is not an output writer. |

The Group 01 builders use `.txt` names but still write comma-delimited CSV
records. The extension is a naming convention, not a format definition.

## 5. Confirmed and unverified requirements

### Confirmed by target code/configuration

* The tested generic route is `ascii_loader_daily.exe`.
* The input is comma-delimited text with one ignored header line.
* Time is read from field 0 as nanosecond time (`nsectime`) in UTC.
* Symbol is expected at field 5.
* Active trade rows identify themselves with `T` at field 4.
* Active trade fields read size from field 6, price from field 7, and trade ID
  from field 8.
* The database examples use daily dates in `YYYYMMDD` form.
* The target's current writers truncate output files and fail on open errors.
* The native CME loader accepts binary/preprocessed MDP input, not these text
  records.

### Unverified

* Whether the installed `ascii_loader_daily.exe` accepts `.txt` extensions
  without any additional configuration. The command uses file content and
  format configuration, but this must be tested on the installed version.
* Whether the external Strategy Studio importer accepts the same ten-field
  `T` and eleven-field PRL rows.
* Whether the external importer requires a header, a different delimiter,
  a different field order, or a particular filename pattern.
* Whether the generic loader's `T` definition accepts a literal `T` field
  exactly as shown in the sample.
* Whether all source timestamps are already UTC nanoseconds. The current
  `ParserBase::format_timestamp` returns `HH:MM:SS.UUUUUU`, which is not the
  configured `%N` numeric representation.
* Whether multiline files spanning dates are accepted for every configured
  database and day-boundary policy.

## 6. Proposed output contract

The target should preserve the existing generic OneTick contract first. The
specification is **provisional until the validation experiment in Section 9
passes**.

### 6.1 Trade file (`T`)

Use one header followed by one comma-delimited row per emitted trade:

```text
COLLECTION_TIME,SEND_TIME,MESSAGE_ID,RAW_TIMESTAMP,TICK_TYPE,SYMBOL,SIZE,PRICE,TRADE_ID,SALE_CONDITION
1730842200123456789,1730842200123440000,12345,1730842200123400000,T,AAPL,100,189.250000,987654321,REGULAR
```

Rules:

* Fields 0, 1, and 3 are unsigned decimal epoch nanoseconds in UTC.
* Field 4 is exactly `T`.
* Field 5 is the canonical downstream symbol, not a numeric venue index.
* Field 6 is a positive integer share/contract quantity.
* Field 7 is a decimal price with a stable precision appropriate to the
  exchange; do not emit an unscaled ITCH integer.
* Field 8 is a stable string or decimal trade identifier.
* Field 9 is a delimiter-safe sale-condition value. If multiple conditions
  are joined with `|`, the pipe must remain the only internal separator.
* Records must be nondecreasing by the selected event timestamp. Equal
  timestamps must retain feed sequence order.

### 6.2 Price-level file (`PRL`)

The checked-in sample establishes an eleven-field target shape:

```text
COLLECTION_TIME,SEND_TIME,MESSAGE_ID,RAW_TIMESTAMP,TICK_TYPE,SYMBOL,PRICE,SIZE,RECORD_TYPE,EVENT_FLAG,BUY_ASK_FLAG
1730842200123456789,1730842200123440000,12345,1730842200123400000,PRL,AAPL,189.250000,100,R,1,1
1730842200123456790,1730842200123440001,12346,1730842200123400001,PRL,AAPL,189.250000,0,Z,1,1
```

Rules:

* Field 4 is exactly `PRL`.
* Field 5 is the canonical symbol.
* Field 6 is scaled decimal price.
* Field 7 is the aggregate size after the lifecycle event.
* `R`/`Z` are the record-type conventions shown by the checked-in sample,
  but their exact Strategy Studio semantics remain unverified.
* Field 10 follows the sample's `1`/`0` buy/ask convention only after this
  convention is confirmed with the downstream consumer.
* The generic loader must receive an active PRL definition before PRL can be
  loaded. The current commented block is not sufficient.

### 6.3 Full diagnostic output

The current full parser output is diagnostic, not a load contract. It may
retain packet/message fields for debugging, but it should be written to a
separate file and never be passed to the generic `T` loader unless its field
positions are deliberately made identical to the active schema.

## 7. Existing naming and persistence scope

The target `CSVBuilder` and Group 01 builders are the reusable persistence
evidence. The following is the migration boundary, not a proposal for a new
storage framework:

```text
<output_root>/<exchange>/<YYYYMMDD>/
  <exchange>_<symbol>_<YYYYMMDD>_trd.txt
  <exchange>_<symbol>_<YYYYMMDD>_prl.txt
  <exchange>_<symbol>_<YYYYMMDD>_full.csv
  <exchange>_<symbol>_<YYYYMMDD>_manifest.json
```

* The loader-facing files should be `.txt` only if the validation experiment
  proves the installed loader accepts them; content remains comma-delimited.
  `.csv` is safer until then because it matches the checked-in examples.
* Output root, exchange, symbol, date, and file type must be configurable
  arguments, not hard-coded absolute paths.
* The existing writer opens the supplied path, truncates it, writes one
  header, and writes comma-delimited rows. Reuse this behavior for the
  migrated output rather than introducing a second writer.
* Group 01's `.txt` defaults (`tick_SYMBOL_YYYYMMDD.txt` and
  `trade_SYMBOL_YYYYMMDD.txt`) are naming conventions that may be adapted
  only if the target invocation needs them; the extension does not define the
  format.
* Minimal glue may validate expected field count, timestamp representation,
  and open/write errors for the migrated rows.
* Atomic temporary files, manifests, multi-date orchestration, and broad
  parallel ordering guarantees are future team decisions, not required for
  this reuse pass.

## 8. Reuse scope and minimal migration glue

This task makes no source changes. The current selective scope is to reuse
existing writers and connect them to the verified target loader contract, not
to create a general output framework:

| Classification | Tick-file scope |
|---|---|
| **EXISTING TARGET CODE — KEEP / CONNECT** | `CSVBuilder`, `ParserBase::add_to_prl`/`add_to_trd`, checked-in T examples, `format.cfg`, and `generic`. |
| **REFERENCE CODE — REUSE / ADAPT** | Group 01 `nasdaq_ss_tick_builder.py` and `nasdaq_ss_trade_builder.py` output-path/header/count patterns; `process_nasdaq.py` failure propagation and stage boundaries. |
| **MINIMAL MIGRATION GLUE** | Align existing rows to the target T/PRL column positions, normalize timestamps, pass configurable output paths, and add only the validation needed to avoid publishing malformed migrated output. |
| **NOT AVAILABLE — FUTURE TEAM DECISION** | A new universal writer framework, manifest system, atomic persistence platform, or a new Strategy Studio file format. |
| **UNVERIFIED / BLOCKED** | PRL semantics, `.txt` extension behavior, and Strategy Studio acceptance without the installed runtime/importer. |

The migration work should be limited to the following files/surfaces:

| Target location | Required change |
|---|---|
| `server/parsers/universal/src/base/CSVBuilder.h` / `.cpp` | Reuse the existing writer; add only field-count/timestamp checks or a small adapter required by the migrated T/PRL rows. Do not replace it with a general persistence framework. |
| `server/parsers/universal/src/base/ParserBase.h/.cpp` | Connect existing `add_to_prl`/`add_to_trd` calls to the target column contract and numeric timestamps. Keep diagnostic full output separate. |
| `server/parsers/universal/src/exchanges/nasdaq/NASDAQParser.h/.cpp` | Adapt existing decoded fields and selected Group 01 behavior to the existing writer; do not make a full ITCH engine a prerequisite. |
| `server/parsers/universal/src/exchanges/cme/CMEParser.h/.cpp` or selected header route | Adapt reused template-46 output to the existing PRL writer; do not route native CME MDP loading through ASCII. |
| `server/parsers/universal/main.cpp` | Supply the smallest configuration/path glue needed to exercise migrated output; do not redesign the runner. |
| `server/dataloaders/format.cfg` / `generic` | Preserve the verified T mapping; add PRL configuration only after runtime verification. |
| `server/dataloaders/README.md` and `server/readme.md` | Document the actual reused output contract and separate native/ASCII routes. |

The Group 01 files should not be copied wholesale. Their writer and
orchestration patterns are references; their P/T column positions and
synthetic sequencing must be adapted to this target contract.

## 9. Required validation experiment

Before calling the format compatible, run the following against the actual
OneTick installation and a small deterministic fixture:

1. Create a one-trade `T` file and a one-add/one-clear `PRL` file using the
   representative rows above.
2. Load each file separately with `ascii_loader_daily.exe`, using a scratch
   database and the exact `format.cfg`/PRL format selected for the test.
3. Capture the loader exit status and stderr. Any nonzero exit status is a
   failure.
4. Query the loaded database using the checked-in Python API with `tick_type`
   `TRD` and `PRL`, selecting collection time, symbol, price, size, trade ID,
   record type, and side.
5. Compare query results to the fixture byte-for-byte for identifiers and
   exactly for integers; compare timestamps and prices numerically with zero
   tolerance after the documented unit conversion.
6. Repeat with the same contents renamed from `.csv` to `.txt`. If behavior
   differs, retain `.csv` as the supported extension.
7. Test only the migrated writer's relevant malformed-row, wrong-width, and
   timestamp-format behavior. Broader atomic persistence, manifests, and
   multi-date file management are future team decisions, not current migration
   requirements.

### Measurable pass/fail criteria

* Loader exit status is zero for both approved fixture files.
* The loader reports zero rejected/malformed records.
* Query row count equals emitted data-row count exactly.
* Every expected symbol, tick type, price, size, ID, and record type is
  present exactly once.
* Timestamp nanoseconds round-trip exactly; no microsecond-only truncation.
* A second load into an isolated database yields identical counts and values.
* `.txt` passes only if its loader result is identical to `.csv`; otherwise
  `.txt` is not an approved extension.
* Any malformed, partial, or count-mismatched output is rejected before the
  final filename is published.
* Strategy Studio compatibility remains **unverified** until its importer
  accepts the same fixture and reproduces the same fields and timestamps.

## 10. Blockers and open decisions

1. No representative CME or NASDAQ raw fixture is checked into the target,
   so exact parser-to-file round trips cannot yet be run.
2. No installed OneTick loader execution result is present in the repository.
3. The PRL schema is shown in examples but disabled in `generic`; its
   `RECORD_TYPE`, event flag, and buy/ask semantics require a real load/query
   test.
4. `ParserBase::format_timestamp` emits a human-readable UTC time with
   microseconds, while `format.cfg` requests numeric nanoseconds. The
   timestamp source and conversion must be selected per exchange before
   implementation.
5. The target NASDAQ parser's order-book and trade output path is incomplete,
   as documented in `02_nasdaq_gap_analysis.md`.
6. The target universal CME parser is unfinished and disabled in the runner,
   as documented in `01_cme_gap_analysis.md`.
7. The actual Strategy Studio importer and its authoritative schema are not
   available in this repository. A Strategy Studio fixture/import test is
   required before claiming that OneTick-compatible text is Strategy Studio
   compatible.
8. Whether `.txt` is accepted by the installed loader is not established by
   source/configuration alone; extension testing is mandatory.

Until these blockers are resolved, the approved statement is: **the target
supports a documented, provisional comma-delimited OneTick ASCII contract for
T records, with PRL pending configuration and validation; it does not yet
prove a generic text tick-file contract for both CME and NASDAQ or Strategy
Studio compatibility.**
