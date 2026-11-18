# CME Parser Gap Analysis

Date: 2026-11-16
Research branch: `research/parser-integration-audit`
Scope: Group 01 CME components only, plus a brief organization-wide search. The findings below describe the
pre-migration target revision. See [05_progress.md](./05_progress.md) for
implementation and verification.

## Revisions and repository identity

The connected target is the current repository
(`ast3wart/OneTick-and-Strategy-Studio-Integration-IE421-Grp13`). The target
working tree was based on commit `6a022284e97f70d5c82c2d5f6bb0dfa687faabc6`.
The primary reference was Group 01 at `e154644ada7d7068a8c5fc6fbe0aa92d19403c5a`.
[Fall 2025 organization](https://github.com/uiuc-fin556-algo-market-micro-fall-2025) · [Pinned Group 01 tree](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/tree/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a)

The Group 01 README describes three CME parser iterations: reading a complete
PCAP into memory, processing packets one at a time, and streaming decompressed
PCAP from `.zst`. It says the third iteration was selected for memory and
throughput, but the committed code still contains all three variants.

## Executive summary

| Area | Group 01 reference | Current target | Gap / conclusion |
|---|---|---|---|
| Input | Raw PCAP for `onePcapParse`; `.zst` piped through `zstd -d -c` for `streamParse` | Raw PCAP through `ParserBase`; separate OneTick native-loader script | The streaming input approach is useful, but must be made a safe, reusable parser mode. |
| Header decoding | Generated SBE `MessageHeader` and generated template codecs | Manual universal parser reads a 42-byte network prefix, technical header, then SBE header | Reuse generated SBE codecs/header definitions, not Group 01's hard-coded byte offsets. |
| Templates | Production-like output path handles template 46; the other reference parser also has 12/47/54/55/56 dispatch | Universal parser dispatches only 50 and 55; header-based parser dispatches 12/46/47/54/55/56 | Template 46 is the directly useful missing market-data path. Templates 47/54/56 need validation before adoption. |
| Instrument scope | Hard-coded `securityID == 134373` (CLM5) | No instrument-specific market-data mapping in universal CME parser | Replace hard-coded filtering with configurable security IDs or symbol mapping. |
| Output | 10-column `COLLECTION_TIME,...,IS_IMPLIED` stream; no symbol column | Generic full CSV plus separate PRL/TRD writers | Group 01 output is not directly compatible with the target loader configuration. |
| OneTick integration | README documents native CME MDP loader and SBE IR generation, but the parser itself writes a Strategy Studio-like text stream | `server/parsers/CME/process_and_load.sh` invokes `pcap_decoder.exe` and `cme_mdp_loader_daily.exe` | Treat native CME loading and parser-to-ASCII loading as separate routes; do not silently mix them. |

## Reference implementation inventory

All paths below are in Group 01 at reference commit
`e154644ada7d7068a8c5fc6fbe0aa92d19403c5a`.

### [`aditya/streamParse.cpp`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/aditya/streamParse.cpp) — preferred algorithmic reference

* `PcapGlobalHeader` and `PcapPacketHeader` (lines 20-35) model the PCAP
  headers.
* `popen_stream` (40-46) streams `zstd -d -c` output without materializing the
  decompressed PCAP.
* `template46` (48-99) wraps `MDIncrementalRefreshBook46`, walks its
  `NoMDEntries` repeating group, filters `securityID == 134373`, converts the
  SBE price mantissa with `* 1e-9`, maps entry types to side/implied flags,
  and writes one row per book entry.
* `main` (101-169) validates arguments, reads the PCAP global header, reads
  packet headers and payloads from the stream, and invokes template 46.
  It emits the header
  `COLLECTION_TIME,SOURCE_TIME,SEQ_NUM,TICK_TYPE,MARKET_CENTER,SIDE,PRICE,SIZE,NUMBER_ORDERS,IS_IMPLIED`
  (125-126).

This is the best reference for bounded-memory processing and per-entry output,
but it is not safe enough to copy verbatim (see defects below).

### [`aditya/onePcapParse.cpp`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/aditya/onePcapParse.cpp) — packet-at-a-time reference

* `template46` (26-72) has the same CL filter, price scaling, side mapping,
  implied handling, and dual capture/source timestamps.
* `main` (100-160) reads one PCAP packet into a vector and decodes the message
  at fixed offsets. It batches text in a `stringstream`, but only flushes after
  10,000 matching packets (153-157).

Use this only as a behavioral comparison. `streamParse.cpp` is the better
starting point because it does not require the extracted PCAP to be resident
in memory.

### [`aditya/cme_parser.cpp`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/aditya/cme_parser.cpp) — multi-template prototype

* The class `cme_parser` contains template writers for 12, 46, 47, 54, 55,
  and 56 (lines 26-65 in the 2025-12-01 version).
* `parse` (approximately lines 170-250) strips the 24-byte global header,
  advances by the packet header, 42-byte network header, and 12-byte
  technical header, then wraps each message with `MessageHeader`.
* `writeToFile` dispatches by template ID (the committed file's final
  dispatch block).
* The 46 writer in this version adds capture/source timestamps and the
  Strategy Studio-like 10-column rows, but it still filters to `134373`.

This file is useful for identifying template coverage and generated-code
entry points, but it is not a clean library: it reads the whole file, owns
raw pointers into one large buffer, and assumes fixed offsets and message
layout.

### [`aditya/multithreadedParse.sh`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/aditya/multithreadedParse.sh)

The script selects `.zst` files in `./data`, extracts dates and times from
filenames, limits virtual memory with `ulimit`, and invokes `./a.out` in two
parallel jobs. It is operational prior art for bounded parallelism, not a
target integration file. It uses GNU `grep -P` and does not propagate a
failure status from all parallel children reliably.

### Generated SBE dependency

The complete pinned tree contains the generated headers for the includes in
both CME sources. `streamParse.cpp::template46` uses `MessageHeader` and
`MDIncrementalRefreshBook46`, which brings in the repeating-group dimensions
and price, entry type, and update-action codecs. `cme_parser.cpp::writeToFile`
enables template 46. The handlers for 12, 47, 54, 55, and 56 are commented out
in that dispatch. Their generated headers are present.

The Group 01 message header and template-46 codec declare schema ID 1,
version 13. The target's existing codecs in
[the CME header directory](../../server/parsers/CME/CME_parser_with_headers/mktdata)
declare version 12. Comparing the two primary codec files showed only schema
version constant changes. The pinned tree includes the generated headers and
the generation instructions, with no CME schema XML at that revision.
[Group 01 generated headers](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/tree/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/aditya) ·
[Group 01 generation instructions](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/aditya/README.md#generating-updated-header-files)

## Current target functionality

### Universal parser

The current universal CME class is
[CMEParser.cpp](../../server/parsers/universal/src/exchanges/cme/CMEParser.cpp)
and [CMEParser.h](../../server/parsers/universal/src/exchanges/cme/CMEParser.h).
At target commit `6a022284e97f70d5c82c2d5f6bb0dfa687faabc6`:

* `parse_payload` starts at offset 42, decodes the 12-byte technical header and
  10-byte CME/SBE message header, counts templates, and applies the allowed-ID
  filter (`CMEParser.cpp:23-83`).
* `parse_by_template_id` dispatches only templates 50 and 55
  (`CMEParser.cpp:85-94`).
* Template 50 returns only `transactTime` and `matchEventIndicator`
  (`CMEParser.cpp:96-104`).
* Template 55 manually extracts instrument-definition fields and returns only
  a small subset, despite decoding many more fields
  (`CMEParser.cpp:106` onward).
* The header explicitly calls the universal CME implementation unfinished and
  points users to the header-based parser:
  [CME README](../../server/parsers/universal/src/exchanges/cme/README.md).

The runner has the CME construction and processing calls commented out while
NASDAQ is the active parser (`server/parsers/universal/main.cpp`, CME setup and
run block). This is evidence that the universal CME path is not currently the
validated end-to-end route.

`ParserBase` provides the reusable integration surface:

* The constructor creates full, PRL, and TRD CSV builders and writes headers
  (`server/parsers/universal/src/base/ParserBase.cpp:9-57`).
* `process_nth_packet` reads the PCAP packet and passes the complete packet to
  the exchange parser (`ParserBase.cpp:712-760`).
* The abstract exchange hook is `parse_payload`; a separate multimessage hook
  exists in `ParserBase.h:321-329`.

### Header-based parser

[cme_parser.cpp](../../server/parsers/CME/CME_parser_with_headers/mktdata/cme_parser.cpp)
uses generated SBE codecs and has dispatch for templates 12, 46, 47, 54, 55,
and 56. It writes a generic
`BlockLength,TemplateID,SchemaID,Version,TemplateInfo` CSV and is described as
the finished parser in its README, but it is not connected to `ParserBase`,
the PRL/TRD writers, or the current loader script. It also reads the entire
input into memory and has no robust malformed-packet handling.

### Manual parser

[one_parse_cme_parser.cpp](../../server/parsers/CME/CME_parser_manual/one_parse_cme_parser.cpp)
has stronger packet-level diagnostics and bounds checks in its extraction
helpers. Its `process_payload` decodes the technical and CME headers and
dispatches templates 50 and 55 (approximately lines 430-600). However, the
committed `main` uses Windows absolute paths and calls `process_nth_packet(5)`
only; it is a debugging tool, not a production pipeline. It also emits verbose
debug output and does not produce Strategy Studio PRL/TRD rows.

### Existing OneTick route

[process_and_load.sh](../../server/parsers/CME/process_and_load.sh) runs the
OneTick `pcap_decoder.exe` for every `.pcap`, gzips generated `.omd_pcap`
files, and invokes `cme_mdp_loader_daily.exe` with a hard-coded database/date
and `templates_FixBinary_v12.sbeir` (lines 4-32). This is a native CME MDP
loader route, not a route through the C++ CSV parser.

## Run 3 output compatibility

“Run 3” is the Group 01 `.zst` streaming implementation
(`aditya/streamParse.cpp`). Its output is attractive because it is one row per
template-46 book entry and carries both capture and transaction timestamps.
However, it cannot be loaded by the current generic ASCII configuration as-is:

1. The output has no symbol column. Column 5 is `SIDE`, while the target
   [format.cfg](../../server/dataloaders/format.cfg) declares
   `symbol_index=5`. A loader would interpret `1`/`2` as the symbol.
2. The output has no explicit event/tick symbol for CL; `MARKET_CENTER` is
   `CME` at column 4, not a symbol.
3. `time_index=0` is compatible with its capture timestamp, but using capture
   time versus CME transaction time must be an intentional contract decision.
4. `SEQ_NUM` is blank. If ordering or deduplication depends on sequence, the
   technical header sequence must be emitted.
5. The output is PRL-like, not the repository's full generic CSV or its
   declared TRD format. The existing target `ParserBase` PRL header has 11
   fields, including symbol and record/flag/ask fields, while Run 3 has 10.

**Recommendation:** adapt the Run 3 row builder into the target CME parser's
`add_to_prl` contract, adding a configurable symbol (for example `CLM5` or
the instrument map's symbol), preserving sequence and both timestamps, and
mapping the implied flag to the target PRL semantics. Do not change
`format.cfg` globally for this output; that would risk the existing IEX route.

## Verified defects

### Reference defects

* **Out-of-bounds reads:** `streamParse.cpp:147-153` indexes bytes 54, 55, 62,
  and 63 and forms `packet.data()+54` without first requiring
  `ph.incl_len >= 64`. A truncated or non-Ethernet packet can cause undefined
  behavior.
* **Incorrect failure policy:** `streamParse.cpp:139-140` stops the entire
  stream when a packet is zero-length or larger than 1 MiB. A bad packet
  should be logged and skipped, unless the format is irrecoverably invalid.
* **Hard-coded instrument:** `streamParse.cpp:72` filters only security ID
  `134373`, and the packet parser has the same condition at `onePcapParse.cpp:52`.
  This is not a general CME parser and may silently discard all other
  contracts.
* **Template coverage mismatch:** Run 3 dispatches only template 46
  (`streamParse.cpp:155-165`) despite the multi-template prototype identifying
  12/46/47/54/55/56. Instrument definitions and other incremental messages are
  therefore absent from Run 3 output.
* **Unflushed final batch:** `onePcapParse.cpp:153-157` flushes only when the
  matching-packet count reaches 10,000 and never flushes remaining
  `stringstream` contents at EOF. This can lose the final partial batch.
* **Missing generated dependencies:** the committed Group 01 tree does not
  contain the generated headers required by the source includes. Building the
  reference requires recovering that dependency bundle.

### Target defects and limitations

* **Universal CME incompleteness:** only templates 50 and 55 are dispatched
  (`CMEParser.cpp:85-94`), and the README labels this path unfinished.
  It cannot produce the template-46 PRL stream needed for CL order-book
  replay.
* **Header/schema output is not a pipeline output:** the header-based parser
  writes template metadata and generated codec text, but does not call the
  target PRL/TRD builders or produce the target loader's symbol field.
* **Short-packet row shape is unsafe for the full CSV contract:**
  `CMEParser.cpp:29-35` returns a packet number plus 12 blanks, while the
  custom header in the runner contains 15 columns. This can create a
  header/data width mismatch.
* **Fixed network offset:** the universal parser assumes offset 42
  (`CMEParser.cpp:43`) without validating Ethernet/IP/UDP headers or VLAN/IP
  variations. Group 01 makes the same assumption; it should be centralized
  and validated rather than copied.
* **Native-loader hard-coded configuration:** `process_and_load.sh:5-6` and
  `32` hard-code paths, date, database, and a relative file list. It is not a
  reusable daily pipeline and does not consume Run 3 text output.

## Suspected defects requiring confirmation

These are source-level concerns that need a fixture or the actual CME feed
before being called verified:

* The reference decoders read little-endian fields by relying on host layout
  and generated-code behavior (`streamParse.cpp:147-153`). Confirm PCAP
  endianness and the exact Ethernet/IP/UDP header lengths for all captures.
* Run 3 maps `E`/`0` to side 1 and all other recognized values to side 2
  (`streamParse.cpp:76-80`). Confirm this mapping against the CME MDP 3.0
  specification and whether `F`/`1` are the intended opposite-side values.
* Run 3 uses `mantissa * 1e-9` (`streamParse.cpp:74`) rather than reading the
  SBE decimal exponent from schema metadata. Confirm that the selected
  instrument and schema version always use exponent -9.
* `streamParse.cpp:108-110` constructs a shell command for `popen`. Confirm
  the input path trust boundary; an untrusted filename would require avoiding
  shell interpretation.
* The native-loader route and CSV route may use different schema/version
  expectations. Confirm that `templates_FixBinary_v12.sbeir` matches the PCAP
  date and the generated codecs before selecting one route.

## Reuse and destination plan

| Reference | Reuse | Destination / adaptation |
|---|---|---|
| `aditya/streamParse.cpp`, `template46` | Bounded streaming loop, repeating-group traversal, capture/source timestamp concept, implied-book mapping | Adapt into `server/parsers/universal/src/exchanges/cme/CMEParser.cpp` as a validated template-46 decoder that calls `ParserBase::add_to_prl`; do not copy fixed offsets or the hard-coded ID. |
| `aditya/cme_parser.cpp`, template dispatch | Evidence of needed generated codecs for 12/46/47/54/55/56 | Use as a coverage checklist. Add generated headers under the existing CME header location only after schema/version provenance is recorded. |
| `aditya/onePcapParse.cpp` | Simple packet fixture behavior and timestamp formatting | Use only for regression expectations; do not use its EOF batching or unchecked indexing. |
| `aditya/multithreadedParse.sh` | Filename date/time filtering and bounded parallelism concept | Adapt later into a parameterized pipeline script, not into the parser itself. |
| Group 01 README CME section | Operational history and `.zst` streaming rationale | Incorporate into integration docs and benchmark plan, not executable code. |

No Group 01 file should be copied directly into
`server/parsers/CME/process_and_load.sh`: that script invokes native OneTick
tools and is a separate input/output route.

## Dependencies and integration requirements

1. Use the target template-46 codec and its `MessageHeader` for the audited
   schema versions. Confirm the schema against representative PCAPs.
2. Reuse the target `ParserBase` and `CSVBuilder` rather than introducing a
   second CSV writer. The parser must emit the existing PRL/TRD field shapes
   and preserve header/data width.
3. Add a configurable instrument map from CME security ID to Strategy Studio
   symbol. Do not retain `134373` as a production constant.
4. Define the timestamp contract: capture time for column 0, CME
   `transactTime` for source time, and sequence number for deterministic
   ordering. Validate nanosecond units and UTC conversion.
5. Decide whether CME ingestion uses the native `cme_mdp_loader_daily.exe`
   route or parser-generated ASCII. If both remain supported, document them as
   separate routes with separate tests and schemas.
6. Parameterize input path, output path, date, database, IR file, and file-list
   location before changing the loader script.

## Reuse-scope correction

The current scope is selective migration, not development of a new CME
parser. Classify work as follows:

| Classification | CME scope |
|---|---|
| **EXISTING TARGET CODE — KEEP / CONNECT** | `ParserBase`, `CSVBuilder`, the target universal parser structure, and the separate native loader script. |
| **REFERENCE CODE — REUSE / ADAPT** | Group 01 `aditya/streamParse.cpp::template46` for bounded template-46 group traversal and capture/source timestamp concepts; `aditya/cme_parser.cpp` for the observed template dispatch and generated-code entry points. |
| **MINIMAL MIGRATION GLUE** | Reuse the existing generated SBE headers, connect template 46 to the existing target PRL writer, map security ID to symbol, and add bounds checks required to compile and safely exercise the reused logic. |
| **NOT AVAILABLE — FUTURE TEAM DECISION** | General CME template coverage beyond the reusable reference paths, a new all-template parser, generalized `.zst` production orchestration, and Strategy Studio replay automation. |
| **UNVERIFIED / BLOCKED** | Reference build/runtime correctness, exact SBE bundle/schema, price/side semantics, and OneTick loading pending real fixtures and runtime evidence. |

## Selective CME migration checklist

- [x] Record the provenance and license/reuse status of the Group 01 files and
      identify the generated SBE headers needed by `template46`. Completed in
      [the progress tracker](./05_progress.md).
- [x] Adapt the reference `template46` traversal into the target universal CME
      parser, using the target's bounds checks and `ParserBase::add_to_prl`.
- [x] Add the symbol-map, sequence/timestamp, and row-shape glue
      required to connect that existing behavior to the target pipeline.
- [x] Run focused compile and synthetic/truncated-packet smoke tests.
- [ ] Validate with a representative exchange capture and OneTick.

## Blockers and necessary tests

### Current blockers

* Representative feed fixtures are needed to check the applicable SBE schema
  versions and on-wire values.
* No CME PCAP fixture is present in the target working tree, so byte-level
  decoding and side/price semantics cannot be executed here.
* The target's documented OneTick adapter currently describes IEX and does not
  establish a tested CME PRL schema. The Run 3 output cannot be loaded safely
  with the current `symbol_index=5` configuration.
* The exact meaning of “Run 3” is inferred from Group 01's README iteration
  list and `streamParse.cpp`; confirm that this is the intended output variant
  before implementation.

### Minimum test matrix before implementation is accepted

1. Compile the adapted template-46 path with the recovered generated headers.
2. Exercise one normal, one multi-entry, one implied, one non-target, and one
   truncated synthetic packet.
3. Check symbol mapping, row width, sequence/timestamp propagation, and
   explicit unsupported-template reporting.
4. Reserve real PCAP, OneTick, and Strategy Studio validation for later
   verification; they are not prerequisites for code discovery or minimal
   migration glue.

## Organization-wide reference search

The organization search covered the public `group_01` through `group_06`
repositories and the organization page's seven listed repositories. Group 01
was the only repository with committed paths specifically containing CME
components (`aditya/cme_parser.cpp`, `aditya/onePcapParse.cpp`,
`aditya/streamParse.cpp`, and generated SBE material). Group 03's repository
is a strategy/report project; Group 04 documents a VWAP strategy; Group 05
documents a weighted order-book imbalance strategy; Group 06 contains a final
report. Their inspected top-level trees/READMEs did not add CME parser
components. Group 02's GitHub repository was empty when queried, and Group 07
was also reported empty by the GitHub API. No additional CME implementation
was found to recommend.

## Final recommendation

Do not rebuild the CME parser from scratch and do not copy Group 01's parser
verbatim. Port the bounded-memory and template-46 repeating-group logic from
`aditya/streamParse.cpp` into the existing universal parser, but use generated
SBE codecs and the target's `ParserBase` writer contracts. Treat Run 3's
10-column output as a behavioral reference only until the symbol, sequence,
PRL schema, and OneTick loading route are explicitly resolved.
