# Design — "The Tape": a VCR-framed, holo-noir explorable sim of the HFT pipeline

**Date:** 2026-12-10
**Owner:** Asher (70%) · Will (30%)
**Tracked on GitHub Projects:** project #2 (`ast3wart`) — cards: *W5 · Asher: 3D Order-Book Viz — engine, interaction, demo*; *W4 · Will: 3D Order-Book Viz — data export + validation*; *W5 · Will: 3D Order-Book Viz — docs, capture, QA*
**Feel-test spike:** https://claude.ai/artifact/RArLE9ZMGfCiVaqei4Fktj (throwaway; proves the look, the dive, free-fly, inspect, and the tape-clock)

---

## 1. Intent & why

The IE421 final project is normally presented with slides. We're replacing the slide deck with a **single explorable 3D environment**: the audience watches us *fly through our own data pipeline* and narrate it live. One instrument frames the whole thing — a **vintage VCR / cassette recorder** — because the project is literally "we taped a market day and can replay it." Scrub the tape, slow it down, and **dive through the screen** into the machine to walk the pipeline in 3D.

Why this, why now:
- **More memorable than slides.** Nobody else will present like this; it demonstrates the system working on real data instead of describing it.
- **It is the project, shown.** Every stage (capture → parse → book → store → strategy → result) is a real thing we built; the sim makes each one visible and interrogable.
- **Portfolio value.** Asher owns the engine end-to-end; it's a strong resume artifact.
- **Timing.** Finals are done; Asher has this week for the heavy build.

## 2. Goals / non-goals / anti-goals

**Goals**
- Replace essentially the entire presentation with the sim.
- Free-fly navigation; pause / slo-mo / fast / rewind / scrub / skip-to-any-trade on a **single global clock**.
- **Click anything → plain-English + real-data explanation.**
- Premium look — explicitly *not* "Roblox": lighting, materials, post-processing carry it.
- Drives real IEX **AAPL 2026-11-03** data (the day we already load & validate).
- Runs **offline/local** on a laptop for the live talk.

**Non-goals**
- Not a general-purpose analytics tool; it's a *narration instrument* for this project.
- Not multiplayer, not web-hosted, not mobile.
- Not tied to OneTick (no license) — reads exported JSON, not a live tick DB.
- Not using Strategy Studio feed-handler internals as a station input beyond what we already have.

**Anti-goals (failure even if it "works")**
- Looks like primitive blocks / flat-lit cubes.
- Fragile live — if it breaks mid-talk there is no slide fallback (see §9).
- So dense/bright it's unreadable, or so sparse it's just a 3D bar chart.
- Six half-built stations that each look unfinished (mitigated by hero + stylized, §7).

## 3. Constraints

- **It is the presentation.** Live-demo risk is real → waypoints + a recorded fallback film are mandatory, not polish.
- **Timeline:** full pipeline + cinematic finish is >1 week. Realistic: **skeleton (all stations, clock, free-fly, real data) this week; global cinematic polish the following week.**
- **Team lanes:** Asher owns engine/interaction/perf/aesthetics/demo; Will owns data export + validation + docs/capture/QA (un-fuckupable, no engine code). Split already on the W4/W5 cards.
- **Data:** the exporter builds on existing `server/dataloaders/onetick_lite.py` (`book_at`, `query_prl`, `query_vwap`, `query_trades`) and the full-day gzipped reference set already on `main`.
- **Standalone app** (not a Claude artifact) → full toolchain allowed (bundler, R3F, postprocessing). The artifact spike was only a feel-test.

## 4. Approaches considered

**A. Slides + one embedded 3D figure.** Safe, conventional, low effort. Rejected: it's the thing we're explicitly moving away from; the 3D becomes a gimmick slide, not the vehicle.

**B. Single hero order-book viz, no pipeline.** Build only the 3D book, present it alongside a couple of slides. Lower risk, less scope. Rejected as the *primary* plan but **retained as the fallback/Phase-1 target** — if time runs short, the hero book + VCR frame alone is still a strong talk.

**C. Full explorable VCR-framed pipeline (CHOSEN).** The whole pipeline as a walkable world under one tape-clock, framed by the recorder. Highest ceiling, highest effort. Chosen because it matches the intent (present the *whole* project by moving through it) and the wow/portfolio goals, and because the scoping trick in §8 (grey-box all, polish globally; hero live + others stylized) makes it achievable with B as a built-in safety net.

## 5. The design — two layers

### 5a. Outer layer: the recorder (the "deck")
Reference: a vintage **portable cassette recorder on a wood tabletop** (chrome body, speaker grille, green-tinted tape window, cream piano-keys, red key, mechanical counter).

- **Wood tabletop** background; chrome recorder body; **green-tinted "tape window" = the CRT**, showing the order book playing behind cassette-glass (tint + glare + scanlines).
- **Cream piano-key transport**, icons *molded on the keycap* (◀◀ REW · ▶▶ F.FWD · ▶ PLAY · ❚❚ PAUSE · ■ STOP). Keys **latch down and stay down** (PLAY/REW/FFWD mutually exclusive; STOP/PAUSE releases), each with a **mechanical ka-chunk** (WebAudio).
- **Red "⏏ ENTER THE TAPE" key** (same chunky style) triggers the dive.
- Mechanical **counter** + REC lamp + brand plate.

### 5b. The dive ("sucked into the tape")
Press the red key (or Enter) → camera rushes into the CRT, the screen **collapses to a scanline and bursts** (VHS tracking warp), and you emerge **inside** in free-cam. **⏏ EJECT** (or Esc) warps back to the deck. The transition is a shader warp on the render target (stylized CSS version in the spike).

### 5c. Inner layer: holo-noir, 60/40 A-dominant
*"Holo-noir"* = a dark machine full of glowing projections.
- **A (Tron/Severance) owns the space:** near-black volumetric void, haze, faint reflective floor, grid horizon into fog.
- **C (Arrival) owns the objects:** translucent, luminous, holographic, soft-edged.
- **Fused per object:** holographic translucent body + crisp **neon edge**. Order-book level = frosted holo-glass you can see through, rimmed with a sharp bid-green / ask-red emissive edge.
- **Discipline — color = meaning:** cool whites/cyans = structure & ambient (grids, haze, glass, inspect cards, labels); saturated neon = semantics (bid-green, ask-red, trade-amber, alerts). Hierarchy by brightness; the hero station blooms brightest.
- **Glue:** the VCR scanline / chromatic-aberration DNA is the same shader vocabulary that reads as "hologram" — so deck ↔ interior cohere. A whisper of timecode + scanline persists inside so it still feels like you're *inside the tape*.

## 6. The global tape-clock
One clock drives every station. Transport semantics map 1:1:
- ▶ play = real-time · ▶▶ = fast · ◀◀ rewind = watch the book **un-build** · slo-mo = frame-crawl · pause = freeze · shuttle/scrub = jump to any instant/trade · **chapter skip = demo waypoints** ("chapters on the tape").
- Pause the world at 10:42:03 and *every* station shows that same instant coherently; slo-mo one trade and watch it ripple wire → book → P&L.

## 7. The six stations (pipeline)
Fly the data flow left→right. **One hero station fully live & gorgeous; the other five stylized but driven by real data** (narrate past them).

1. **The Wire** — raw IEX packets as fiber-optic light pulses down a translucent conduit.
2. **The Parser** — a prism: one packet-beam splits into **trades (T)** and **book updates (PRL)** streams.
3. **The Book** *(HERO)* — events build the 3D book: holo-glass slabs (price→X offset-from-mid, size→Y, time→Z), the **mid price as a glowing ribbon** curving through time, trades bursting as ripples, a sweeping now-plane. Dive/inspect lives here.
4. **The Proof** — two translucent book-ghosts (OneTick-lite vs independent reference) overlapping with a seam of light; a floating **0 mismatches**.
5. **The Strategy** — a focused node pulsing when it acts, firing light-darts at the book; inventory as a tilting balance.
6. **The Result** — P&L as a liquid aurora ribbon over a baseline (green above / red below).

## 8. Navigation & inspect
- **Free-fly:** WASD move, Q/E down/up, Shift boost, drag to look, scroll to zoom.
- **Waypoints / chapters** = number-key snap-fly to each station so we're never lost mid-talk.
- **Click-anything inspect:** one consistent holographic glass card everywhere — click a packet / level / trade / strategy node → real data + plain-English "here's exactly what this is." Same card style across all six stations = one world.

## 9. Build plan, tech, fallback
- **Order:** grey-box the *entire* world first (all stations, clock, free-fly, real data, plain materials) → then **one global polish pass** (lighting, post-processing, material system, particles) lifts everything to cinematic at once. Premium look is global infrastructure, not per-station labor.
- **Shared systems built once:** material/shader system, particle system, the inspect-card system, the global clock, the data loader. Stations differ in layout, share components.
- **Tech (Asher's call):** React-Three-Fiber + drei + the `postprocessing` library (bloom / DoF / SSAO / glass nearly free), HDRI env for PBR, **InstancedMesh + delta-replay** for 60fps across a full day.
- **Data path:** Will's exporter extends `onetick_lite` helpers to emit **JSON per station** (book slices, trades, mid, P&L series) to a schema **Asher defines**; Will's validator asserts shape (N levels, sorted timestamps, no nulls, sizes≥0). This is the W4 card.
- **Fallback (mandatory):** a **recorded flythrough video** (Will's W5 capture task, upgraded) — if the live sim hiccups, play the film and keep narrating. Phase-1 safety net = approach **B** (hero book + VCR frame) is independently demo-able.

## 10. Team split (on the cards)
- **Asher (70%, W5 card):** JSON schema (the interface), Three.js engine (book-as-landscape, camera/orbit, now-plane), interaction + inspect/dive, data→geometry mapping, performance, aesthetics, scripted demo.
- **Will (30%, W4 + W5 cards):** `export_book_json.py`, `validate_json.py`, generate datasets (W4); scout demo moments, README + controls cheatsheet + screenshots, cross-browser QA + capture the GIF/film (W5). No engine code.

## 11. Left to the builder
- Exact JSON schema fields & bucketing granularity (adaptive vs fixed 1s) — Asher to pin when the engine's data needs settle; start with fixed buckets.
- Which station is the "fully live" hero if not the Book (default: the Book).
- Whether the five non-hero stations get real geometry or stylized real-data "scenes" in Phase 1 (default: stylized; upgrade opportunistically).
- Exact waypoint camera poses and the scripted demo beat list (depends on Will's "scout demo moments").

## 12. Open calls made in this doc (confirm if any are wrong)
- **Phase-1 fallback = approach B** (hero book + VCR frame), independently demo-able — my call, for safety.
- **Tech = R3F + drei + postprocessing** — my call (standalone app, not artifact).
- **Price axis = offset-from-mid with a mid-ribbon** (book stays centered; ribbon shows the price path) — carried from our discussion.
- **Non-hero stations stylized in Phase 1** — my call, to keep full-pipeline scope achievable.
