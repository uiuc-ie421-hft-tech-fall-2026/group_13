# NYSE Level 3 loader: scoping note (week 4 stretch)

**Author:** Evan Carl, Nov 28 2026. It's a starting point for discussion with Asher: we co-own the NYSE Level 3 loader, which is project goal 5. Nothing here is built yet.

## Goal
Load NYSE **order-by-order** data (Level 3) into OneTick: every add, modify, replace, delete and execution, each with its own order ID. Strategy Studio and Xinning's book checks can then rebuild the full order book, not just price-level totals.

## What already exists
`server/parsers/NYSE/NYSE_parser.cpp` (Fall 2024, about 350 lines) already decodes the NYSE XDP order-level messages:

| Message type | Handler | Decoded fields (from the code's byte offsets) |
|---|---|---|
| 100 Add Order | `parse100` | source time ns, symbol index, symbol sequence number, order ID, price, volume, side, firm |
| 101 Modify Order | `parse101` | order ID, price, volume, side, position change |
| 102 Delete Order | `parse102` | order ID |
| 103 Order Execution | `parse103` | order ID, trade ID, price, volume, printable flag, 4 trade-condition bytes |
| 104 Replace Order | `parse104` | old and new order ID, price, volume, side |
| 106 Add Order Refresh | `parse106` | the same fields as Add, from refresh/snapshot packets |
| 110 Non-Displayed Trade | `parse110` | trade ID, price, volume, conditions |

The unfinished `universal/src/exchanges/nyse/` version says "does not support multi-messages"; use `parsers/NYSE/` instead. **So decoding is mostly done.** What's missing is everything around it.

## Gaps between that code and a usable loader
1. **It reads the whole capture into RAM** (`vector<uint8_t> bytes` holds the entire file). That can't handle a multi-GB day. **Fix:** reuse `iex_parser_mt`'s input stage (memory-mapped or `read()` batches, cut at pcap record boundaries) and its reader → workers → writer pipeline. Decoding is independent per message, as for IEX, so the same design and tests carry over.
2. **There are no tickers, only a "SymbolIndex".** XDP identifies symbols by number. The mapping to tickers comes from Symbol Index Mapping messages, or from NYSE's reference data file. **Without it, the rows can't be keyed by symbol in OneTick.**
3. **Prices are written raw.** XDP prices are integers with a **per-symbol price scale**, which also comes from the symbol mapping. The code prints the integer as is. *To confirm in the spec:* field widths and the scale encoding.
4. **It assumes a fixed 46-byte network header** (Ethernet with a VLAN tag + IPv4 + UDP). It should read the EtherType instead, so captures with and without VLAN tags both work. IEX has the same assumption (42 bytes).
5. **Output format:** today it writes a wide "orderbook" CSV with raw fields, plus partly filled PRL/TRD files. We need one agreed **order-event schema** and a OneTick loader config for it, like `dataloaders/format.cfg` + `generic` for IEX.
6. **There's no sample data.** No NYSE capture is on this machine, and `parsers/NYSE/Data/` is empty. **This is the main blocker.**

## Proposed output schema (to agree with Asher)
One row per order event, in feed order:

`Packet Capture Time, Send Time, Message ID, Source Time, Event (A/M/R/D/E/X), Symbol, Order ID, New Order ID, Side, Price, Size, Exec Size, Trade ID, Conditions, Symbol Seq Num`

- **`Message ID`** is the same idea as IEX: a running count in feed order, so tools can merge and sort as they do now.
- **`Symbol Seq Num`** (per symbol, from the feed) lets a validator detect gaps symbol by symbol.

## Validation plan (reuse week 3's approach)
- A **synthetic-capture regression test**, like `server/tests/test_iex_parsers.py`, built from the XDP spec layouts.
- A **validator:** every modify, replace, delete and execution must reference a live order ID; sizes never go negative; per-symbol sequence numbers have no gaps; output is in feed order.
- An **end-to-end check with Xinning's book reconstruction:** for one symbol, rebuild the Level 2 book from the Level 3 events and check it is consistent: never crossed or locked when an update completes.

## Questions for Asher, the professor or the TA
1. Where can we get an NYSE XDP Integrated Feed capture? A course dataset, the Fall 2024 group's data, or NYSE sample files. **Without one, nothing can be tested.**
2. How should OneTick store order-level data: a new tick type with the schema above, or an existing OneTick order-book schema?
3. Is one symbol (for example AAPL on NYSE) for one day enough for the course deliverable?

## Effort estimate (weeks 5–6), once a capture is available
| Task | Estimate |
|---|---|
| Streaming/multithreaded input (reuse the IEX pipeline) + EtherType handling | 1 day |
| Symbol mapping + price scaling | 1 day (depends on where the mapping comes from) |
| Output schema + OneTick loader config (with Asher) | 1 day |
| Synthetic test + validator + book check | 1–2 days |
| **Total** | **about 4–5 days.** The 2024 decoder saves most of the decoding work. |
