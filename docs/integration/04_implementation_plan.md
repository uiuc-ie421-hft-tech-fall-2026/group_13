# Selective CME/NASDAQ Code-Reuse Migration Plan

**Status:** Implementation and validation tracked in [05_progress.md](./05_progress.md)
**Date:** 2026-11-16
**Research branch:** `research/parser-integration-audit`
**Target:** `ast3wart/OneTick-and-Strategy-Studio-Integration-IE421-Grp13`
**Target revision audited:** `6a022284e97f70d5c82c2d5f6bb0dfa687faabc6`
**Primary reference:** [Group 01 at `e154644ada7d7068a8c5fc6fbe0aa92d19403c5a`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/tree/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a)

This plan corrects the scope of the earlier roadmap. It covers selective
migration of existing Fall 2025 and target functionality, plus minimal glue
needed to connect that functionality. It is not a commitment to develop a
complete CME/NASDAQ engine, a new writer framework, or a full downstream
validation system.

## 1. Scope rules

| Classification | Meaning in this plan |
|---|---|
| **EXISTING TARGET CODE — KEEP / CONNECT** | `ParserBase`, `CSVBuilder`, the universal exchange parsers, target NASDAQ handlers, target loader configuration, and the native CME loader route. |
| **REFERENCE CODE — REUSE / ADAPT** | Specific Group 01 functions/files listed in the task table below. |
| **MINIMAL MIGRATION GLUE** | Bounds checks, generated-header/build wiring, symbol/field mapping, writer calls, and configuration needed to compile and connect reused code. |
| **NOT AVAILABLE — FUTURE TEAM DECISION** | Functionality absent or incomplete in both repositories. It is listed only as a limitation, not as active work. |
| **UNVERIFIED / BLOCKED** | Behavior requiring missing fixtures, generated dependencies, OneTick runtime, or a Strategy Studio importer. |

No task below authorizes a fresh protocol decoder, complete order-book
engine, correction ledger, generalized persistence framework, comprehensive
multithreading redesign, or Strategy Studio integration.

## 2. Ordered migration tasks

### REUSE-CME-01 — Select and provenance-check CME template-46 code

**Objective:** Identify the exact reusable CME implementation and its
dependencies without claiming that the reference builds or runs.

**Source:** Group 01 `aditya/streamParse.cpp::template46` and
`aditya/cme_parser.cpp` template dispatch at the reference revision above.

**Destination:** Target universal CME path:
`server/parsers/universal/src/exchanges/cme/CMEParser.h/.cpp`, with generated
headers under the existing CME header location if approved.

**Migration:** Record source file/function, license/reuse status, required SBE
schema/header bundle, and the target parser hook. Do not copy the full
reference folder.

**Depends on:** None.

**Validation:** Source inventory, provenance record, and build-dependency list.

**Acceptance:** The selected template-46 traversal, generated codec names,
and missing dependencies are explicitly mapped; no reference-runtime claim is
made.

### REUSE-CME-02 — Adapt template-46 book output to the target writer

**Objective:** Bring across the existing template-46 repeating-group behavior
with only the glue needed to emit the target's existing PRL row shape.

**Source:** Group 01 `streamParse.cpp::template46`; target
`ParserBase::add_to_prl` and `CSVBuilder`.

**Destination:** `server/parsers/universal/src/exchanges/cme/CMEParser.cpp`
and the target's existing PRL path.

**Migration:** Add bounded reads required for safe adaptation; replace the
hard-coded `securityID == 134373` with the target's existing/configurable
symbol mapping; preserve capture/source timestamp and entry/implied concepts;
map fields to the existing writer. Do not add general template coverage.

**Depends on:** `REUSE-CME-01`.

**Validation:** Compile, synthetic normal/multi-entry/implied/truncated
packet smoke tests, row-width checks, and explicit unsupported-template logs.

**Acceptance:** Reused template-46 behavior reaches the target writer with
correct field count and no unchecked short-packet access. Real feed and
OneTick correctness remain unverified until fixtures/runtime exist.

### REUSE-NASDAQ-01 — Adapt existing NASDAQ reference components selectively

**Objective:** Identify and, if selected by the team, adapt only useful
existing NASDAQ components rather than building a new parser.

**Sources:** Group 01 `anton/src/ingest/nasdaq_ss_tick_builder.py`,
`PriceLevelBook`, `emit_p_line`, and `dump_depth_by_price` (SHA
`009134ac7a98cb12dd27814076d39c48fab0a910`); Group 01
`nasdaq_ss_trade_builder.py` `emit_t_line`/`dump_trades` (SHA
`6dfaf1f18eee1aa41134f1e50215791bdb9cf8d9`); target universal
`NASDAQParser.cpp` handlers and `ParserBase`.

**Destination:** Target NASDAQ universal parser directory, only for selected
state/output behavior; retain the target's existing handlers.

**Migration:** Port the behavioral portions needed for L2 or trade output,
adapt fields to target writers, and record unresolved E/B/correction behavior.
Treat the Python code as partial prior art, not proof of a complete engine.

**Depends on:** `REUSE-CME-01` is not required; this task can proceed after
the target team selects the NASDAQ component to reuse.

**Validation:** Compile and run focused synthetic lifecycle/trade cases
against the migrated component; compare expected aggregate/row results.

**Acceptance:** Every migrated function has a source path/SHA, destination,
and adaptation note. Missing full lifecycle/correction functionality is
explicitly excluded.

### REUSE-NASDAQ-02 — Connect existing NASDAQ framing and multimessage hook

**Objective:** Adapt only the inspected framing behavior needed to connect
existing target NASDAQ handlers to multi-message input.

**Source:** Group 01 `pcap_to_itch_converter.py`,
`moldudp64_to_itch_frames` (SHA
`f8e1dfb29a63f476c8b9d31f0b78388a33d680df`); target
`NASDAQParser::parse_multimessage_payload` and `ParserBase::process_packets`.

**Destination:** Existing universal NASDAQ parser, not a third standalone
parser.

**Migration:** Reconcile verified message boundaries and lengths with the
target hook; preserve the target architecture. Do not invent protocol values
where framing cannot be verified.

**Depends on:** `REUSE-NASDAQ-01` only if its output consumes the framing;
otherwise independently startable.

**Validation:** Synthetic one/multi-message payloads, offset/length guards,
and intentional `multiMessage=true` smoke run.

**Acceptance:** Existing target handlers receive the expected message count
without silently treating a whole MoldUDP64 packet as one ITCH message.
Real PCAP semantics remain unverified without a fixture.

### REUSE-TICK-01 — Reuse existing text writers and align output

**Objective:** Use target writers and Group 01 output conventions to produce
the target's existing loader-facing rows, without creating a universal writer
framework.

**Sources:** Target `CSVBuilder`, `ParserBase::add_to_prl`/`add_to_trd`,
`server/dataloaders/format.cfg`, `server/dataloaders/generic`; Group 01
`nasdaq_ss_tick_builder.py` and `nasdaq_ss_trade_builder.py` output-path,
header, and count-reporting patterns.

**Destination:** Existing target base/writer and loader configuration files.

**Migration:** Align selected migrated rows to the active T contract and
provisional PRL shape; normalize numeric nanosecond timestamps; add only
field-count/path validation needed for the adapted output.

**Depends on:** `REUSE-CME-02` or `REUSE-NASDAQ-01`, depending on which output
is wired first.

**Validation:** Synthetic T/PRL rows, header/data width, timestamp formatting,
and existing writer error behavior. OneTick load remains a separate check.

**Acceptance:** Migrated rows use the target's documented field positions and
do not rely on `.txt` extension renaming. No new persistence architecture is
introduced.

### REUSE-VALIDATE-01 — Run focused migration smoke checks

**Objective:** Verify that selected reused code compiles and connects without
claiming exchange or downstream correctness.

**Sources/destinations:** The files changed by the preceding migration tasks.

**Depends on:** Completed selected tasks among `REUSE-CME-02`,
`REUSE-NASDAQ-01`, `REUSE-NASDAQ-02`, and `REUSE-TICK-01`.

**Validation:** Build the affected target components; run synthetic/truncated
fixtures; check output row counts, field widths, and explicit error paths.
If the OneTick runtime is available, perform a small T load/query check, but
do not make Strategy Studio access a prerequisite.

**Acceptance:** Build and focused smoke results are recorded per migrated
component, with failures and unverified assumptions clearly identified.

## 3. Deliberately excluded future decisions

The following are not active migration tasks:

* full CME template 12/47/54/55/56 coverage beyond a specifically selected
  existing reusable component;
* a new complete NASDAQ ITCH decoder, order-book engine, correction ledger,
  or repair of the standalone reader's empty dispatch unless separately
  authorized;
* generalized atomic writers, manifests, multi-date orchestration, or a new
  file format;
* complete OneTick PRL schema design where the runtime has not been tested;
* Strategy Studio licensing/import validation;
* broad multithreading redesign, scalability benchmarking, NYSE Level 3,
  visualization, or unrelated documentation.

These remain useful limitations and future team decisions, not commitments
for this correction pass.

## 4. Branch/PR grouping

* `feature/reuse-cme-template46`: `REUSE-CME-01`, `REUSE-CME-02`.
* `feature/reuse-nasdaq-components`: selected `REUSE-NASDAQ-01`,
  `REUSE-NASDAQ-02`.
* `feature/reuse-tick-output`: `REUSE-TICK-01`.
* `feature/validate-reused-components`: `REUSE-VALIDATE-01`.

This grouping is available if the changes are submitted as separate PRs.
The local implementation and its checks are recorded in
[05_progress.md](./05_progress.md).

## 5. Blockers and evidence boundaries

* The pinned Group 01 tree includes generated version-13 CME codecs. The
  target includes version-12 codecs. Real-feed compatibility remains open.
* No representative CME/NASDAQ fixture is present in the target checkout.
* OneTick loader execution and PRL semantics are not captured.
* Strategy Studio importer/access is unavailable.
* Group 01 pins `itchfeed==1.0.6`. The selected C++ paths use the existing
  target ITCH handlers. [Group 01 requirements](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/requirements.txt)
* Reuse permission for the selected Group 01 CME and NASDAQ sources was
  confirmed and recorded in [05_progress.md](./05_progress.md).

Compilation or synthetic tests can establish migration integrity, but not
market-data correctness or downstream compatibility.
