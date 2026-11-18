# NASDAQ Parser Gap Analysis

Date: 2026-11-16
Research branch: `research/parser-integration-audit`
Scope: NASDAQ/ITCH parsing and ingestion at the pre-migration target
revision. See [05_progress.md](./05_progress.md) for implementation and
verification.

## Revisions and repository identity

The connected target is
`ast3wart/OneTick-and-Strategy-Studio-Integration-IE421-Grp13`. The working
tree is on `research/parser-integration-audit`, based on target commit
`6a022284e97f70d5c82c2d5f6bb0dfa687faabc6`.

The primary reference is Group 01 at `e154644ada7d7068a8c5fc6fbe0aa92d19403c5a`.
[Fall 2025 organization](https://github.com/uiuc-fin556-algo-market-micro-fall-2025) · [Pinned Group 01 tree](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/tree/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a)

The file SHAs cited
below are the GitHub content SHAs at that revision. Group 02 and Group 07
were empty when queried; the inspected Group 03–06 trees did not contain
NASDAQ/ITCH parser components. Group 01 is therefore the only organization
repository with a substantive NASDAQ implementation found in the committed
trees.

## Executive summary

| Area | Target behavior | Group 01 reference | Assessment |
|---|---|---|---|
| PCAP framing | Standalone C++ reader assumes a 46-byte prefix; universal parser assumes one message payload per parser call or a fixed 46-byte NASDAQ prefix | `pcap_to_itch_converter.py` decodes Ethernet/IP/UDP and MoldUDP64 explicitly | The reference framing is safer and should be the source of truth for Databento TotalView-ITCH PCAPs. |
| ITCH handlers | Universal parser declares/dispatches S, R, H, Y, L, V, W, K, J, h, A, F, E, C, X, D, U, P, Q, B, I, O | `itchfeed` message classes cover the order lifecycle and trade messages used by the Python builders | Target has broad field parsers but no validated order-book state. |
| Order book | No order map or price-level aggregation in target NASDAQ parser | `PriceLevelBook` tracks add, execute, cancel, delete, and replace | Port the state-machine behavior, not the Python output code verbatim. |
| Sequencing | Universal output uses packet number/timestamps; Group 01 builders use synthetic `seq_num = 1` | MoldUDP64 sequence is read but not propagated into output; ITCH timestamps are used | Both paths lose feed sequence fidelity. This is a data-integrity gap. |
| Scaling | Target returns raw integer prices and quantities | `itchfeed` decoded prices are used as floats; builders format to four decimals | Target must explicitly apply ITCH price scale (normally 1/10000 for Nasdaq TotalView-ITCH) and preserve raw values where needed. |
| Output | Target full CSV plus generic PRL/TRD writers | Group 01 emits 12-column P and 11-column T Strategy Studio-style CSVs | Neither output is directly proven compatible with the target `format.cfg`; symbol and column contracts must be made explicit. |

## Reference implementations inspected

### Group 01 Python ingestion pipeline

#### [`anton/src/ingest/pcap_to_itch_converter.py`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/pcap_to_itch_converter.py)

File SHA:
`f8e1dfb29a63f476c8b9d31f0b78388a33d680df`.

`moldudp64_to_itch_frames` (lines 21-70 in the reference file) validates the
20-byte MoldUDP64 header, reads message count as big-endian, reads each
big-endian two-byte message length, and writes
`0x00 <one-byte length> <ITCH body>` frames for the `itchfeed` parser.
`pcap_to_itch` (approximately lines 73-173) uses `dpkt.pcap.Reader`, handles
IPv4 and IPv6, filters UDP, optionally filters a UDP port, and skips malformed
Ethernet packets and incomplete MoldUDP64 messages.

This is the most useful reference for input handling. It also exposes a
limitation: it reads the count and message lengths and leaves the
MoldUDP64 sequence number unused. It skips messages longer than 255 bytes rather than failing,
which is acceptable only if the ITCH framing dependency truly has a one-byte
length field.

#### [`anton/src/ingest/nasdaq_ss_tick_builder.py`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/nasdaq_ss_tick_builder.py)

File SHA:
`009134ac7a98cb12dd27814076d39c48fab0a910`.

`PriceLevelBook` (approximately lines 39-190) maintains:

* `orders[order_id] = {side, price, size}`;
* aggregated `levels[side][price] = {size, num_orders}`;
* add, partial execution, partial cancel, delete, and cancel/replace
  transitions;
* an event for every changed price level, including zero-size level clears.

`emit_p_line` (approximately lines 209-249) writes collection/source time,
synthetic sequence, tick type `P`, market center, side, price, aggregate size,
order count, implied flag, reason, and partial flag.

`dump_depth_by_price` (approximately lines 256-750) filters the parser to
`AFECXDU`, filters symbol at add messages, tracks the order lifecycle, emits
one or two level events for replace, and maps reasons:

| ITCH type | Reference operation | Reference reason |
|---|---|---:|
| A/F | Add order | 2 |
| E/C | Execute | 5 |
| X | Partial cancel | 3 |
| D | Full delete | 4 |
| U | Cancel/replace | 8 |

The code is a useful behavioral specification for L3-to-L2 aggregation. It
does not preserve feed sequence, does not track the remaining quantity in the
trade-only order map, and uses Python `float` prices.

#### [`anton/src/ingest/nasdaq_ss_trade_builder.py`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/nasdaq_ss_trade_builder.py)

File SHA:
`6dfaf1f18eee1aa41134f1e50215791bdb9cf8d9`.

`emit_t_line` (approximately lines 58-112) writes an 11-column trade row.
`dump_trades` tracks A/F/X/D/U when E executions are requested, handles P,
Q, C, and E trade classes, and uses the order book to recover an E execution
price. It explicitly documents that E has no price and that C carries a
separate execution price.

The builder's default trade set is P plus E. This is a design choice, not
proof that it is the correct Strategy Studio trade policy: visible E trades
need order-state recovery and P messages represent non-displayable trades.
Cross Q and broken B handling need an explicit downstream policy.

#### [`anton/src/ingest/process_nasdaq.py`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/process_nasdaq.py)

File SHA:
`7c71c1b5473f39a6184b2c552a76ef87d817af17`.

`process_nasdaq_pipeline` orchestrates `.zst -> .pcap -> .itch -> ticks`,
extracts a trade date from filenames, supports skipping individual stages,
passes subprocess arguments as a list, and stops on a failed stage. It is
useful operational prior art, but it imports a `config.py` not present in the
committed Group 01 root queried here, so it is not independently runnable
from the repository snapshot.

#### [`anton/src/ingest/nasdaq_loader.py`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/nasdaq_loader.py)

File SHA:
`d66ea7719a9673723a4b3e37cf5778c28fbba1cb`.

`dump_trades` demonstrates a minimal P-only loader using `MessageParser` and
outputs `ts_ns,symbol,price,shares`. It is useful as a small fixture/reference
for P decoding, but it is not a Strategy Studio or OneTick-compatible schema.

#### [`anton/src/ingest/utc_nasdaq_timestamp_converter.py`](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/ingest/utc_nasdaq_timestamp_converter.py)

File SHA:
`601b91a871e75edb5396005f25ddf39a8eeec388`.

This script converts combined CSV collection/source timestamps by adding a
fixed four-hour offset. It is not safe as a general timezone implementation:
the offset is not derived from the trade date and does not model EST versus
EDT. It should not be reused in production without replacing it with
date-aware timezone conversion.

### Target C++ standalone decoder

The target contains the corresponding C++ family:

* [NasdaqParser.cpp](../../server/parsers/NASDAQ_ITCH/src/danny-pcap-decoder/NasdaqParser.cpp)
  (target blob SHA `c0dbefe0af03fb15f686817be74edd4d5ba2fb8b`);
* [itch_common.cpp](../../server/parsers/NASDAQ_ITCH/src/danny-pcap-decoder/itch_common.cpp)
  (target blob SHA `0147111d4b4e372999811eb6e2987c8515248565`);
* [itch_reader.cpp](../../server/parsers/NASDAQ_ITCH/src/danny-pcap-decoder/itch_reader.cpp)
  (target blob SHA `fe38d03e4ede944c73a10dfe61ee54d60ccdf35c`).

`NasdaqParser::parse_next_message` contains output cases for all major ITCH
message types (S/R/H/Y/L/V/W/K/J/h/A/F/E/C/X/D/U/P/Q/B/I/O), but the reader
does not provide messages: `Reader::nextMessage` has a `switch` whose only
branch is `default`, which advances one byte and continues. It never sets an
`expectedMessageLength` or returns a frame. The standalone parser is
therefore not a functioning end-to-end decoder despite its broad handler
surface.

`itch_common.cpp` contains field decoders for the same message set and uses
big-endian conversion, but it performs unaligned pointer casts such as
`*(uint64_t*)(data + 5)` and has no input-length argument. It assumes the
caller already validated the exact ITCH message length.

### Target universal NASDAQ parser

The target universal implementation is:

* [NASDAQParser.h](../../server/parsers/universal/src/exchanges/nasdaq/NASDAQParser.h);
* [NASDAQParser.cpp](../../server/parsers/universal/src/exchanges/nasdaq/NASDAQParser.cpp);
* [ParserBase.h](../../server/parsers/universal/src/base/ParserBase.h);
* [ParserBase.cpp](../../server/parsers/universal/src/base/ParserBase.cpp).

At target commit `6a022284e97f70d5c82c2d5f6bb0dfa687faabc6`:

* `parse_by_message_type` dispatches all 22 listed ITCH message codes
  (`NASDAQParser.cpp:130-181`).
* `parse_multimessage_payload` assumes a 46-byte prefix, then reads common
  message fields and dispatches each message (`NASDAQParser.cpp:62-128`).
* Individual handlers decode fields, but price fields remain raw `uint32_t`
  values (`NASDAQParser.cpp:320-415`).
* The constructor hard-codes a full-output header and calls
  `setBigEndian(true)` (`NASDAQParser.cpp:3-21`).
* `ParserBase::add_to_prl` and `add_to_trd` exist, but the NASDAQ parser never
  calls them. The generic PRL helper also contains a placeholder AAPL/MSFT
  predicate in `ParserBase.h:101-105`, not a NASDAQ order-book implementation.
* `server/parsers/universal/main.cpp` has the NASDAQ parser enabled, but calls
  `process_packets` without enabling its `multiMessage` argument in the
  active call. Thus the multi-message NASDAQ path is not selected by the
  current runner.

## ITCH message coverage matrix

The matrix distinguishes handler presence from verified usable output. “Field
handler” means the target universal parser has a function; it does not mean
the message contributes to an order book or a OneTick tick.

| Code | ITCH message | Target universal handler | Group 01 reference use | Order-book role | Assessment |
|---|---|---|---|---|---|
| S | System Event | Yes | Parser dependency, not book state | Session open/close/reset | Handler exists; session-state behavior missing. |
| R | Stock Directory | Yes | Symbol filtering via add messages | Locate-to-symbol mapping | Handler exists; no persistent locate map. |
| H | Stock Trading Action | Yes | Not used in P builder | Halt/trading-state gate | Handler exists; no gate. |
| Y | Reg SHO Restriction | Yes | Not used | Reference metadata | Handler exists; no downstream use. |
| L | Market Participant Position | Yes | Not used | Attribution metadata | Handler exists; no downstream use. |
| V | MWCB Decline Level | Yes | Not used | Market-wide control | Handler exists; no downstream use. |
| W | MWCB Status | Yes | Not used | Market-wide control | Handler exists; no downstream use. |
| K | IPO Quoting Period Update | Yes | Not used | IPO metadata | Handler exists; no downstream use. |
| J | LULD Auction Collar | Yes | Not used | Trading constraint metadata | Handler exists; prices are unscaled. |
| h | Operational Halt | Yes | Not used | Trading-state gate | Handler exists; no gate. |
| A | Add Order | Yes | `PriceLevelBook.on_add` | Create order | Core path exists only in reference Python. |
| F | Add Order MPID | Yes | `PriceLevelBook.on_add` | Create order | Core path exists only in reference Python. |
| E | Order Executed | Yes | `on_exec`; price recovered from order | Reduce/remove order | Target has no state or price recovery. |
| C | Order Executed With Price | Yes | `on_exec`; explicit price available | Reduce/remove order/trade | Target decodes fields but does not emit trade/book output. |
| X | Order Cancel | Yes | `on_cancel` | Reduce remaining quantity | Target has no state. |
| D | Order Delete | Yes | `on_delete` | Remove order | Target has no state. |
| U | Order Replace | Yes | `on_replace`, emits old/new level events | Replace old ID with new ID | Target has no state; old/new identity must be preserved. |
| P | Non-Cross Trade | Yes | Trade builder supports P | Time-and-sales | Target has no TRD emission. |
| Q | Cross Trade | Yes | Optional trade-builder support | Auction/time-and-sales | Target has no policy or TRD emission. |
| B | Broken Trade | Yes | Not safely reversed in builders | Trade correction | Target has no correction state. |
| I | NOII | Yes | Not used | Auction imbalance | Target has no specialized output. |
| O | Retail Price Improvement | Yes | Not used | Market metadata | Target has no specialized output. |

## Current versus reference functionality

### Input and framing

The Group 01 converter explicitly understands Databento's MoldUDP64
encapsulation: session ID, 64-bit packet sequence, message count, then
length-prefixed ITCH messages. The target universal parser's 46-byte offset
does not document whether its input is a raw ITCH message, a MoldUDP64 packet,
or a network packet containing one message. This ambiguity is material: a
MoldUDP64 packet can contain many messages and requires per-message lengths.

The standalone target reader has a 46-byte `headerOffset_` and appends the
remaining packet bytes into a buffer, but its `nextMessage` switch is
unimplemented. It is therefore not a usable alternative to the Python
converter.

### Message decoding

The target universal parser has more visible handler coverage than the Group
01 Python builders, which intentionally filter to the order lifecycle and
trade messages. However, the target handlers return raw rows only. They do
not maintain symbol mappings, order state, price levels, execution-price
lookup, or trade corrections.

The Group 01 `PriceLevelBook` is the only inspected implementation that
actually reconstructs L2 from L3 events. It handles partial executions,
partial cancels, full deletes, and replacement touching two price levels.
It should be treated as the behavioral reference for a target C++ book.

### Timestamps and sequencing

ITCH message timestamps are nanoseconds since midnight. Group 01 converts
them to a date-qualified string with `ns_since_midnight_to_str`, but the
converter does not preserve the MoldUDP64 packet sequence. The depth/trade
builders assign a synthetic output sequence starting at 1.

The target universal parser includes PCAP capture timestamp in its full-row
metadata through `ParserBase`, and decodes the ITCH timestamp as a six-byte
big-endian value. It does not currently convert the ITCH timestamp to a
date-qualified UTC nanosecond value for PRL/TRD output, nor does it retain
MoldUDP64 sequence. Capture time and exchange event time must remain separate
fields; substituting one for the other can reorder events.

### Price and quantity

Shares/quantities are integral counts and should remain integer values.
ITCH TotalView prices are fixed-point values whose scale must be applied
according to the selected protocol version/schema. The target returns raw
integer price fields in `parse_add_order`, `parse_order_executed_with_price`,
`parse_trade_non_cross`, and related handlers. Group 01's `itchfeed` objects
expose decoded prices as floats and format them to four decimals in tick
builders.

This is a verified representation gap, but the exact scale must be confirmed
against the feed/schema fixture before changing code. Do not infer scale from
the first observed price.

## Verified defects

### Target defects

1. **Standalone C++ reader never returns a message.** In
   `server/parsers/NASDAQ_ITCH/src/danny-pcap-decoder/itch_reader.cpp`,
   `Reader::nextMessage` has only a `default` switch branch. It increments
   `bufferPos_` and loops; the parser cannot reach its message handlers.
2. **Universal parser has no order-book reconstruction.**
   `NASDAQParser::parse_by_message_type` dispatches fields but no handler
   updates an order map or price levels. E/C cannot recover price for a plain
   execution, and X/D/U cannot change aggregate book state.
3. **Universal NASDAQ parser is not connected to PRL/TRD writers.**
   `parse_payload` and `parse_multimessage_payload` return rows only;
   neither calls `ParserBase::add_to_prl` or `add_to_trd`.
4. **Active runner does not select multimessage mode.**
   The active `process_packets` call in `server/parsers/universal/main.cpp`
   uses the default `multiMessage=false`, despite the NASDAQ parser defining
   `parse_multimessage_payload`.
5. **Raw price units are emitted.**
   The target handlers return raw `uint32_t` prices. No scale conversion is
   applied before full CSV, PRL, or TRD integration.
6. **No persistent stock-locate mapping.**
   The target parses R and per-message stock fields, but does not retain
   directory metadata to resolve later messages that identify only
   `stockLocate`.
7. **Header/data contracts are inconsistent.**
   The target constructor supplies a 19-column custom full header while the
   individual `parse_payload` rows do not consistently include packet metadata
   or the same number of fields. `ParserBase` prepends packet number and
   capture time only in its batch path. This needs a column-count test before
   ingestion.
8. **Malformed-message handling is incomplete.**
   `parse_multimessage_payload` breaks on the first exception and does not use a
   length-prefixed per-message boundary, so one malformed message can discard
   the rest of the packet.

### Reference defects or limitations

1. `pcap_to_itch_converter.py` reads MoldUDP64 packet sequence but does not
   validate continuity or propagate it to output.
2. `PriceLevelBook._bump_level` deletes a level when `new_size <= 0 OR
   new_n <= 0`. A malformed over-cancel or inconsistent order count can
   silently erase a nonzero level; the behavior should be guarded and counted.
3. The reference depth builder filters symbol only on A/F additions. This is
   workable when every tracked order begins with an add, but it cannot resolve
   an execution or correction for an order missing its add and does not use a
   persistent Stock Directory locate map.
4. Reference depth and trade outputs use synthetic sequence numbers, so they
   cannot establish feed order across files or recover MoldUDP64 gaps.
5. `utc_nasdaq_timestamp_converter.py` applies a fixed four-hour adjustment;
   it is not date-aware for EST/EDT.
6. The C++ standalone decoders use unaligned pointer casts and no message
   length checks in `itch_common.cpp`. A malformed/truncated frame can cause
   undefined reads.

## Suspected defects and untested behavior

These findings require a real PCAP or generated byte fixtures before being
classified as verified:

* The target's 46-byte NASDAQ prefix may be correct for its intended feed, but
  it is not proven to be correct for Databento MoldUDP64 PCAPs. A fixture must
  establish Ethernet, IP, UDP, MoldUDP64, and ITCH offsets.
* The exact ITCH price scale and any version-specific message lengths must be
  checked against the capture's protocol version. Raw integer output is
  definitely not normalized, but the correct divisor is not verified here.
* Whether the C++ universal parser's `extract_field` safely handles all
  six-byte timestamps and alignment cases depends on its safe-mode settings and
  input; the intended big-endian path is present, but no NASDAQ golden-packet
  test was found.
* The `itchfeed` framing convention (`0x00`, one-byte length) is asserted by
  Group 01's converter but cannot be independently validated without the
  dependency/version used by that repository.
* The reference builders' handling of E executions, C executions with a
  different price, Q crosses, and B broken trades needs message-level
  fixtures. In particular, a broken trade requires reversing a previously
  emitted trade or maintaining a correction ledger.

## Reusable components and proposed destinations

The scope is selective migration, not a commitment to build a complete
NASDAQ engine:

| Classification | NASDAQ scope |
|---|---|
| **EXISTING TARGET CODE — KEEP / CONNECT** | The universal parser's 22 message dispatch and field handlers, `ParserBase`, and the target output hooks. |
| **REFERENCE CODE — REUSE / ADAPT** | Group 01 `PriceLevelBook` and its `emit_p_line`/lifecycle logic; `nasdaq_ss_trade_builder.py` policy and E-price recovery; `pcap_to_itch_converter.py` as framing prior art. |
| **MINIMAL MIGRATION GLUE** | Adapt the existing Python behavior to the target C++ parser, connect symbol/price/time fields to existing writers, and enable the already-declared multimessage hook after focused tests. |
| **NOT AVAILABLE — FUTURE TEAM DECISION** | A new full ITCH decoder, correction ledger, complete lifecycle engine, or replacement standalone parser. These are not current migration tasks. |
| **UNVERIFIED / BLOCKED** | Exact protocol framing/scale, `itchfeed` dependency provenance, and end-to-end output correctness without a fixture/runtime. |

| Reference component and revision | Reuse | Proposed target location | Justification |
|---|---|---|---|
| Group 01 `anton/src/ingest/pcap_to_itch_converter.py`, SHA `f8e1dfb29a63f476c8b9d31f0b78388a33d680df` | MoldUDP64 framing and UDP extraction prior art | Adapt only the required framing logic into the existing universal NASDAQ parser; do not create a third parser by default. | The target's fixed-offset path does not represent multi-message MoldUDP64 packets. |
| Group 01 `anton/src/ingest/nasdaq_ss_tick_builder.py`, SHA `009134ac7a98cb12dd27814076d39c48fab0a910` | `PriceLevelBook` transitions and reason mapping | Adapt the existing behavior into the target NASDAQ parser only if the team selects L2 output; preserve it as partial reference code. | It is the only inspected implementation that reconstructs aggregate price levels. |
| Group 01 `anton/src/ingest/nasdaq_ss_trade_builder.py`, SHA `6dfaf1f18eee1aa41134f1e50215791bdb9cf8d9` | P/Q/C/E trade policy and E price recovery | NASDAQ-specific emission logic in `server/parsers/universal/src/exchanges/nasdaq/NASDAQParser.cpp`, calling `ParserBase::add_to_trd` | It documents required lifecycle context for trades. |
| Group 01 `anton/src/ingest/process_nasdaq.py`, SHA `7c71c1b5473f39a6184b2c552a76ef87d817af17` | Stage orchestration and failure boundaries | Parameterized script under `server/parsers/NASDAQ_ITCH` | It is useful after the target's actual loader schema is defined. |
| Target `server/parsers/NASDAQ_ITCH/src/danny-pcap-decoder/itch_common.cpp` | Field offsets and big-endian primitives | Replace unsafe pointer casts with bounded readers; keep protocol structs | Existing handlers cover the field set but need length-safe decoding. |
| Target `server/parsers/universal/src/exchanges/nasdaq/NASDAQParser.cpp` | Existing ParserBase integration and handler dispatch | Extend in place; do not create a third parser | Preserves current universal architecture and enables PRL/TRD writers. |
| Target `server/parsers/universal/src/base/ParserBase.{h,cpp}` | CSV builders and writer APIs | Reuse `add_to_prl`/`add_to_trd`; add no parallel CSV contract | Avoids another incompatible Strategy Studio schema. |

The Group 01 Python `itchfeed` package itself cannot be copied as a source
component: its package source and pinned dependency metadata were not present
in the inspected repository tree. Treat it as an external dependency with a
version recorded in any future implementation.

## Output-format compatibility

The target's current [format.cfg](../../server/dataloaders/format.cfg) uses
`symbol_index=5`, `time_index=0`, comma delimiter, one header row, and
nanosecond time format. The target's generic PRL header is:

`Packet Capture Time, Send Time, Message ID, Raw Timestamp, Tick Type, Symbol, Price, Size, Record Type, Flag, ASK`

The reference P output has 12 columns:

`COLLECTION_TIME,SOURCE_TIME,SEQ_NUM,TICK_TYPE,MARKET_CENTER,SIDE,PRICE,SIZE,NUM_ORDERS,IS_IMPLIED,REASON,IS_PARTIAL`

The reference T output has 11 columns:

`COLLECTION_TIME,SOURCE_TIME,SEQ_NUM,TICK_TYPE,MARKET_CENTER,PRICE,SIZE,FEED_TYPE,SIDE,TRADE_COND_TYPE,TRADE_COND`

Neither puts `SYMBOL` at target column 5. Under the current generic loader
configuration, a reference P row would make `SIDE` look like the symbol and a
reference T row would make `PRICE` look like the symbol. This is a verified
ingestion incompatibility. A NASDAQ-specific format file or a target-side
column adapter is required; changing the shared IEX `format.cfg` globally is
not safe.

The reference builders also write human-readable datetime strings, while the
target `format.cfg` declares `%N` nanoseconds. The timestamp representation
must be normalized before OneTick loading. Preserve both capture and ITCH
event time, but select one explicit `time_index` for the feed contract.

## Selective NASDAQ migration checklist

- [x] Reuse the target universal parser's existing message handlers.
- [ ] Adapt the inspected `PriceLevelBook` behavior only as a focused,
      source-traceable order-state component if L2 output is selected.
- [x] Adapt reference non-cross trade (`P`) output to the existing trade
      writer. E price recovery, Q and C output, and B corrections are deferred.
- [x] Connect the converter's MoldUDP64 framing logic to the existing universal
      parser.
- [x] Run focused compile, synthetic message, and writer-schema smoke tests.
- [ ] Validate a representative exchange capture and OneTick T load.

## Data-integrity risks and required tests

### Highest-risk integrity failures

1. **Wrong framing:** treating MoldUDP64 as one ITCH message can shift every
   subsequent field.
2. **Price scale loss:** raw integer prices produce values 10,000 times too
   large if the standard four-decimal scale applies.
3. **Missing lifecycle state:** ignoring X/D/U/E leaves stale or inflated
   price levels.
4. **Synthetic sequencing:** output sequence cannot detect packet gaps or
   preserve feed ordering.
5. **Timestamp substitution:** capture timestamps and ITCH event timestamps
   represent different clocks.
6. **Symbol loss:** stock locate and fixed-width stock fields must be normalized
   consistently; padded strings must not create duplicate symbols.
7. **Trade duplication/correction:** emitting both E and P without a policy,
   or ignoring B corrections, can overstate volume.

### Required tests

1. MoldUDP64 packet with zero, one, and multiple ITCH messages.
2. Packet sequence gap, duplicate sequence, truncated MoldUDP64 body, invalid
   message length, non-UDP packet, IPv4, and IPv6.
3. Golden bytes for every order-lifecycle message A/F/E/C/X/D/U, checking
   message length, timestamp, order ID, shares, side, and price.
4. Add → partial E → partial X → D lifecycle with expected per-level size and
   order count.
5. Add → U replacement at the same and a different price, checking old-level
   clear and new-level add.
6. Unknown execution/delete/replace and over-cancel behavior.
7. P, Q, C, E, and B trade policy tests, including a broken trade correction.
8. R directory mapping followed by messages that identify only stock locate.
9. ITCH timestamp conversion around midnight and EST/EDT dates.
10. Price-scale and fixed-width-symbol normalization tests.
11. Full, PRL, and TRD CSV header/data width and nanosecond-unit checks.
12. OneTick query-back and Strategy Studio replay comparison against a
    reference order-book model.

## Blockers

* No NASDAQ PCAP or raw ITCH fixture is present in the target repository, so
  the 46-byte target prefix, actual MoldUDP64 layout, message lengths, and
  price scale cannot be executed or byte-verified here.
* Group 01 pins `itchfeed==1.0.6` and `dpkt==1.9.8`. The C++
  migration uses the target ITCH handlers.
  [Group 01 requirements](https://github.com/uiuc-fin556-algo-market-micro-fall-2025/group_01/blob/e154644ada7d7068a8c5fc6fbe0aa92d19403c5a/anton/src/requirements.txt)
* The target's loader configuration documents an IEX-oriented generic schema;
  no tested NASDAQ-specific OneTick format file was found.
* The intended production parser path is ambiguous between the standalone
  `NASDAQ_ITCH` decoder and the universal parser. The recommended direction is
  to extend the universal parser and retire or repair the standalone reader,
  but implementation should wait until the input contract is chosen.

## Final recommendation

Do not copy the Group 01 Python builders as an independent production path.
Use `pcap_to_itch_converter.py` as the framing reference, port the
`PriceLevelBook` lifecycle semantics into a bounded C++ component, and extend
the existing universal NASDAQ parser to emit the target PRL/TRD contracts.
Before implementation, obtain one representative PCAP/ITCH fixture and pin
the ITCH parser/schema version. The current target handler coverage is broad,
but it is not yet a functioning order-book or OneTick/Strategy Studio
pipeline.
