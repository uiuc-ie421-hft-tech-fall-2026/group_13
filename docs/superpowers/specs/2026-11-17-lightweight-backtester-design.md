# Lightweight Backtester — Design (first end-to-end run)

**Date:** 2026-11-17 · **Owner:** Asher (stations 2–3) · **Status:** first working version (spike → milestone)

## Intent / why
Strategy Studio is a stretch (needs a custom vendor-compiled OneTick adapter) and OneTick access is queued. We need to prove the **whole pipeline works end to end without SS/OneTick**: parsed IEX data → a backtest engine → the team's actual strategy → real P&L/inventory on a real trading day. This is the W2 harness, delivered, and the thing to show Prof. Lariviere.

## Goals
- Replay parsed IEX AAPL (2026-11-03) trades + book updates in event-time order.
- Reconstruct the L2 order book from PRL events.
- Run **Xinning's Week 1 strategy spec** (merged) against it.
- Simulate fills, track inventory and P&L, flatten at shutdown.
- Produce a results summary + chart (P&L, inventory, fills) over 10:00–11:00 ET.

## Non-goals / anti-goals
- Not a validated or profitable result — a *working* end-to-end run is the milestone (prof said profitability isn't the bar).
- Not a replacement for SS; if SS access arrives, the strategy still ports there.
- Not the final fill model — queue position is left to Xinning (her lane).

## Constraints
- Data read from `~/Documents/IEX_DATA/parsed/full/` (macOS Full Disk Access required — fixed).
- Order by **Send Time** (IEX event time) to avoid the 37s capture-clock offset.
- Python 3 + pandas/numpy/matplotlib (available).

## Approaches considered
1. **Port the strategy into Strategy Studio.** Rejected: SS unavailable; custom adapter needed.
2. **Feed text-tick into SS via FIFO.** Rejected for tonight: still needs SS running.
3. **Standalone Python backtester (chosen).** Unblocked, fast, fully in our control, demo-able, and it's exactly the W2 harness. Fill model is simpler than SS's, which we document.

## Key decisions (the "how")
- **Fill model (trade-through):** a resting bid fills when a trade prints at a price ≤ the bid; a resting ask fills when a trade prints ≥ the ask. Fill qty = min(order qty, trade qty). No queue position. **Xinning reviews/refines this.**
- **P&L:** cash from fills + inventory marked at current mid; flatten residual at mid at 10:59:30.
- **Strategy:** implements Xinning's spec §3–§9 (fair value = mid + 0.01·imbalance − 0.02·(q/100); 5-level imbalance; passive-clamped ±1¢ quotes; ±100 hard cap with same-side working-qty accounting; requote on price change / fill / 500ms age; stale-data & wide-spread & loss-limit cutoffs).

## Left to the builder
- Exact requote cadence tuning, markout windows in the metrics, chart styling.

## Credit
Strategy spec: Xinning (W1, merged PR #10). Harness + engine: Asher. Reference for text-tick/pipeline ideas: FIN556 group_01.
