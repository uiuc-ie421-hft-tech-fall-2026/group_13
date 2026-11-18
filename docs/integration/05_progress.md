# Selective Code-Reuse Migration Progress

**Status:** Selected migration complete. Synthetic validation passed.
**Last updated:** 2026-11-17
**Date initialized:** 2026-11-16
**Branch:** `research/parser-integration-audit`
**Plan:** [04_implementation_plan.md](./04_implementation_plan.md)

This tracker replaces the former feature-development roadmap. It records only
selective migration, minimal glue, and proportional validation. It does not
authorize development of missing parser systems.

## Status definitions

| Status | Meaning |
|---|---|
| `NOT STARTED` | Migration task has not begun. |
| `IN PROGRESS` | Work is actively underway. |
| `BLOCKED` | A required source, dependency, permission, or evidence is unavailable. |
| `MIGRATED — UNVERIFIED` | Existing code was adapted, but exchange/downstream evidence is incomplete. |
| `VERIFIED` | Migration and its focused acceptance checks passed; this does not imply full product completion. |
| `DEFERRED` | Team deliberately postponed the selective migration. |

## Progress table

| ID | Existing source and reusable scope | Destination | Depends on | Status | Focused validation |
|---|---|---|---|---|---|
| `REUSE-CME-01` | Template-46 traversal, dispatch, and codec provenance | Universal CME parser and existing generated headers | None | **VERIFIED** | Checked the complete pinned tree, compared codec versions, and compiled the target codec API. Reuse permission confirmed. |
| `REUSE-CME-02` | Template-46 price-level repeating group | Universal CME parser and PRL writer | `REUSE-CME-01` | **VERIFIED** | Four synthetic PRL rows across schema versions 12 and 13. Checked multiple entries and messages, outright/implied sides, a delete, symbol filtering, short blocks, and unsupported templates. |
| `REUSE-NASDAQ-01` | Non-cross trade (`P`) branch of the Group 01 trade builder | Universal NASDAQ handler and T writer | `REUSE-NASDAQ-02` for the PCAP path | **VERIFIED** for selected component | Five synthetic trades with scaled prices, trimmed symbol, full-width match ID, and session-based timestamps. `PriceLevelBook` and the remaining trade branches are deferred. |
| `REUSE-NASDAQ-02` | MoldUDP64 message framing | Existing NASDAQ multimessage hook | None | **VERIFIED** | Single and multiple frames, IPv4/IPv6, VLAN and IPv4 options, heartbeat/end-of-session, malformed lengths, and an intentional `multiMessage=true` run. |
| `REUSE-TICK-01` | Existing target writer and Group 01's explicit output-path pattern | `CSVBuilder`, `ParserBase`, universal runner, and exchange output calls | `REUSE-CME-02`, `REUSE-NASDAQ-01` | **VERIFIED** | Checked 10-field T and 11-field PRL headers and rows, UTC nanosecond fields, open failures, and input/output alias rejection. |
| `REUSE-VALIDATE-01` | Focused migration smoke checks | Universal runner and affected parsers | Selected migrations above | **VERIFIED** | Linked the universal runner. Synthetic acceptance checks passed under AddressSanitizer and UndefinedBehaviorSanitizer. |

## Source map

The pinned Group 01 tree is `e154644ada7d7068a8c5fc6fbe0aa92d19403c5a`. The source SHAs below identify
the file contents. On 2026-11-17 the requester confirmed permission to
reuse and adapt the CME and NASDAQ code for this repository. The upstream
tree has no repository license file. [Fall 2025 organization](https://github.com/uiuc-fin556-algo-market-micro-fall-2025) ·
[Pinned Group 01 tree](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/tree/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a)

| Source and blob SHA | Target and adaptation |
|---|---|
| [`aditya/streamParse.cpp::template46`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/aditya/streamParse.cpp#L48-L99), `8728294260cdeec2d61668d9da9efd7e42f40c36` | [`CMEParser::emit_template_46`](../../server/parsers/universal/src/exchanges/cme/CMEParser.cpp). Reuses the `wrapForDecode` and `NoMDEntries` traversal, capture and source timestamps, and implied-side classification. Bounds each message and group, uses a configured security ID-to-symbol map, and calls the existing PRL writer. |
| [`aditya/cme_parser.cpp::writeToFile`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/aditya/cme_parser.cpp#L234-L260), `25d5adeefcd7b56d91331904c9b1bdc92fe03919` | The active dispatch in the reference is template 46. The target's `CMEParser::parse_multimessage_payload` uses the observed message-size and SBE header layout. Existing target handlers still handle 50 and 55 in diagnostic mode. |
| [`aditya/MessageHeader.h`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/aditya/MessageHeader.h), `715f447e0415e5693d4234d7a59d254d15c6d38b`, and [`aditya/MDIncrementalRefreshBook46.h`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/aditya/MDIncrementalRefreshBook46.h), `f521ed99e4d617cdb46ab591544e59eabb78d7c7` | The target [generated codec tree](../../server/parsers/CME/CME_parser_with_headers/mktdata) supplies the required headers, including the price, type, update-action, and group-dimensions codecs. The two primary headers differ only in schema version constants. The migration reads schema ID 1 versions 12 and 13 using the checked-in codecs. |
| [`pcap_to_itch_converter.py::moldudp64_to_itch_frames`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/pcap_to_itch_converter.py#L27-L70), `f8e1dfb29a63f476c8b9d31f0b78388a33d680df` | [`NASDAQParser::parse_multimessage_payload`](../../server/parsers/universal/src/exchanges/nasdaq/NASDAQParser.cpp). Takes bounded message bodies from the UDP payload and calls the existing ITCH handlers. Uses each frame's actual MoldUDP64 sequence. `Utils::udp_payload` adapts the reference converter's Ethernet/IP/UDP selection. |
| [`nasdaq_ss_trade_builder.py::dump_trades` (P branch)](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/nasdaq_ss_trade_builder.py#L358-L417) and [`emit_t_line`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/nasdaq_ss_trade_builder.py#L71-L122), `6dfaf1f18eee1aa41134f1e50215791bdb9cf8d9` | `NASDAQParser::emit_non_cross_trade` uses the target's P decoder and `add_to_trd`. The migration emits symbols present in the capture, retains the 64-bit match number, and uses the existing OneTick T field positions. |
| [`nasdaq_ss_tick_builder.py::PriceLevelBook`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/nasdaq_ss_tick_builder.py#L44), `009134ac7a98cb12dd27814076d39c48fab0a910` | Deferred. The scope selected here covers NASDAQ non-cross trades and framing. |

## Build and run

Run from the repository root in Bash or Zsh with a C++17 compiler.

```sh
c++ -std=c++17 -O2 -pthread \
  server/parsers/universal/main.cpp \
  server/parsers/universal/src/base/{CSVBuilder,ParserBase}.cpp \
  server/parsers/universal/src/utils/{ThreadPool,Utils}.cpp \
  server/parsers/universal/src/exchanges/{cme/CMEParser,nasdaq/NASDAQParser,cboe/CBOEParser,nyse/NYSEParser}.cpp \
  -o /tmp/ie421-parser

/tmp/ie421-parser cme INPUT.pcap OUTPUT.csv SECURITY_ID SYMBOL
/tmp/ie421-parser nasdaq INPUT.pcap OUTPUT.csv SESSION_MIDNIGHT_EPOCH_NS
```

Both commands take little-endian Ethernet PCAP with microsecond capture
timestamps and run the universal multimessage path. They emit in capture
order. Use chronologically ordered captures for loading. The NASDAQ command
takes one feed session. Pass the Unix epoch nanoseconds corresponding to
midnight for that session's trade date and time zone. ITCH timestamps are
relative to midnight. The T output uses the converted ITCH time for Send Time
and Raw Timestamp. [Nasdaq TotalView-ITCH 5.0](https://www.nasdaqtrader.com/content/technicalsupport/specifications/dataproducts/NQTVITCHSpecification.pdf) ·
[MoldUDP64](https://www.nasdaqtrader.com/content/technicalsupport/specifications/dataproducts/moldudp64.pdf)

CME PRL uses capture time, packet SendingTime, packet sequence, and
template TransactTime. New and change use `R`. Delete uses `Z` and size
zero. `Flag` is 1 for implied entries and `ASK` is 1 for offers.
These CME field mappings are provisional pending a real capture and OneTick
PRL validation. The 11-field shape has no order-count column. See
[the tick-file specification](./03_tick_file_spec.md).

## Session history

### 2026-11-16 — Reuse-scope correction

| Item | Evidence |
|---|---|
| Files modified | `docs/integration/01_cme_gap_analysis.md`, `02_nasdaq_gap_analysis.md`, `03_tick_file_spec.md`, `04_implementation_plan.md`, `05_progress.md`. |
| Application source changes | None. |
| Commits / PRs | None. |
| Validation | Cross-document source/target scope review; task-ID and status consistency checks; `git diff --check`. |
| Result | Former 18-task feature roadmap replaced with six selective migration/validation tasks. No task is marked verified. |
| Remaining issues | Generated CME headers, fixtures, licensing, OneTick runtime/PRL behavior, and Strategy Studio access remain unresolved. |

### 2026-11-17 — Selected migration and focused validation

| Item | Evidence |
|---|---|
| Files modified | Universal runner, `ParserBase`/`CSVBuilder`, the CME and NASDAQ parser pairs, and `Utils`. Updated integration docs 01 through 05. |
| Upstream verification | GitHub file reads plus `curl -fsSL 'https://api.github.com/repos/uiuc-fin556-algo-market-micro-fall-2025/group_01/git/trees/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a?recursive=1'`. The listing was complete with 209 entries. It includes the generated CME codec headers and a requirements file that pins `itchfeed==1.0.6` and `dpkt==1.9.8`. [Group 01 requirements](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/requirements.txt) |
| Build | The command above with Apple Clang and the macOS SDK. The full link reported an existing NYSE string-plus-integer warning. A second build of the affected CME and NASDAQ units used `-O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all`. |
| Smoke command | `python3 /tmp/ie421-grp13-migration/smoke.py` generated temporary PCAPs, invoked the real CLI, and asserted the CSV data and error paths. Fixtures and test driver were kept in the local temporary directory. |
| NASDAQ results | Five T rows. Checked both single and multiple frames, malformed bodies followed by valid frames, sequence/ID values above 32 bits, invalid ITCH timestamps, and short UDP and MoldUDP64 payloads. |
| CME results | Four PRL rows. Checked v12/v13, more than one message/entry, implied bid and offer, outright bid, deletion, unknown security ID, invalid action, unsupported template and version, and truncated SBE groups. |
| Writer and reader results | Header and data widths, numeric epoch nanoseconds, input/output alias rejection, missing output directory, invalid CSV symbol, short PCAP record, and oversized record checks passed. `git diff --check` passed. |
| Commits / PRs | Changes are in the local working tree on `research/parser-integration-audit`. |

Append dated entries here with changed files, validation commands, results,
and unresolved items.

## Decision log

| Date | Decision | Rationale |
|---|---|---|
| 2026-11-16 | Prioritize existing CME template-46 reuse, then useful partial NASDAQ components, then output glue. | Matches the extra-credit objective and available reference code. |
| 2026-11-16 | Keep target universal parser/writers and native CME route. | Avoids duplicating target infrastructure or mixing native and ASCII routes. |
| 2026-11-16 | Treat Group 01 NASDAQ code as partial behavioral reference. | `PriceLevelBook` exists, but the target has no validated complete order-book/output path. |
| 2026-11-16 | Do not require Strategy Studio access for migration. | It is unavailable and is downstream validation, not code-reuse work. |
| 2026-11-16 | Confirm licensing/provenance before copying reference code. | Public visibility does not establish reuse permission. |

## Remaining work

- [x] Complete the selected CME template-46, NASDAQ framing and non-cross trade, and tick writer migration.
- [x] Build the runner and run focused synthetic acceptance checks.
- [ ] Validate exchange semantics on representative CME and NASDAQ captures. The checkout contains no captures.
- [ ] Load and query a NASDAQ T file with OneTick when the runtime is available. Check CME PRL semantics after an active PRL loader definition is available.
- [ ] Revisit NASDAQ `PriceLevelBook` and additional trade output only if selected for a later migration. E price recovery, cross and printable execution policy, broken-trade corrections, and Strategy Studio import remain outside this pass.
