# Design: Strategy Studio feed replay + lossless-round-trip validation

**Date:** 2026-11-18
**Owner:** Asher (stations 2–3: OneTick load/query + Strategy Studio replay/integration)
**Status:** approved (owner handed over the "how"; design calls recorded below)

## Intent / why
The real deliverable of this project is the **data pipeline**, not the trading
strategy: take a raw exchange capture, make it queryable/replayable, and feed it
into a strategy environment. The fragile, vendor-specific part the professor
flagged is the **OneTick → Strategy Studio (SS) adapter** — a custom-compiled
component we don't have and can't build.

This work proves we can feed SS **without** that adapter, over the documented
`TextTickReader` / `DepthUpdateByPrice` text-tick format, and — in the same
artifact — proves the data survives that path **losslessly and in order**. That
is the "trust the pipeline" story a practitioner cares about most, and it is the
integration seam for the OneTick core (W3).

## Goals
- Stream our parsed IEX data as a **live feed** over a real named pipe (FIFO) in
  SS text-tick format, producer and consumer running concurrently.
- Consumer independently reconstructs the L2 order book **only from the wire
  bytes**, modeling SS `DepthUpdateByPrice` semantics (side-aware levels,
  partial flag).
- **Reconcile** the replayed book against the source book (built directly from
  the parsed CSVs) at many checkpoints → prove 0 mismatches, order preserved.
- Report **throughput** (ticks/sec through the feed) and a **reconciliation
  plot** (source vs replayed best bid/ask overlaid).
- Work for **any** parsed day/symbol; default to Nov 3 AAPL.

## Non-goals
- Running actual Strategy Studio (we don't have it). The consumer is a faithful
  stand-in for its reader **in the documented format** — we prove our output is
  well-formed and lossless in exactly that format, not that SS ran it.
- Touching the parser, the strategy spec, or the query docs (other teammates'
  lanes). Everything here lives in `tools/` and reuses `backtester/order_book.py`.
- Profitability / strategy behavior — out of scope by design; that's the smoke
  test, not the point.

## Anti-goals (would make this a failure even if it "works")
- A consumer that shares a code path with the writer such that a match proves
  nothing. The reader must parse the wire format **independently**.
- A "demo" that fakes the feed (reads the CSV directly instead of the FIFO).
- Hidden lossiness (e.g. silently dropping partial-flag or crossed-book cases).

## Approaches considered
1. **File hand-off only** — writer emits a text-tick file, reader loads it.
   Rejected: doesn't demonstrate a *live* feed and doesn't resemble how SS is
   actually fed; weak proof of the integration seam.
2. **Real FIFO, producer + consumer concurrent, independent reconstruction**
   (chosen). A genuine streaming feed over `os.mkfifo`; the consumer never sees
   the CSVs. This is the honest, convincing proof and is forward-compatible:
   when OneTick access lands, the producer swaps from "CSV→text-tick" to "query
   OneTick→text-tick" and the same consumer is unchanged.
3. **Socket/TCP feed** — more "realistic" transport. Rejected for now: adds
   network/port complexity for no extra proof value; FIFO is what SS's file
   reader path models. Noted as a possible later extension.

## How (decided)
- `tools/text_tick_reader.py` — parses SS text-tick lines back into typed
  events (`TradeTick`, `BookTick`) and drives an `OrderBook`. Pure, no I/O;
  this is the independent reconstruction brain. Reuses
  `backtester/order_book.py` (the book model is Asher's, already tested) so the
  thing under test is the **serialization**, not a second book implementation.
- `tools/ss_feed.py` — producer helpers: given parsed CSVs, emit merged,
  feed-ordered text-tick lines; write them to a stream (FIFO or file) with
  optional pacing (`asap` for throughput, `realtime` paced by timestamps).
- `tools/ss_feed_demo.py` — the demo: create a FIFO, run producer (thread) +
  consumer (main), reconcile at checkpoints, print the report, write the plot.
- `tools/tests/test_text_tick_reader.py` — TDD: writer→reader round-trip on
  known ticks; book matches source; partial-flag preserved; size-0 removes a
  level; crossed/empty book handled.

### Reconciliation definition
Source book = `OrderBook` with all PRL events applied from the CSV. Replayed
book = `OrderBook` with all `P`-line events applied as parsed from the wire by
the reader. Only `P` lines move the book (`T` trades don't). A match at every
checkpoint ⇒ the text-tick format preserved every book-affecting field ⇒
lossless. Checkpoints: every N source `P` events plus a final full-book diff.

### What's left to the builder
- Checkpoint interval and plot styling (cosmetic).
- Whether to also stream through a gzip FIFO variant (nice-to-have).

## Forward compatibility (why this isn't throwaway)
The consumer is the same component that will sit downstream of OneTick. W3's
"OneTick load + query-back" only needs to produce the same text-tick lines from
a OneTick query instead of from CSVs; this consumer + reconciliation harness
becomes the acceptance test for that path.
