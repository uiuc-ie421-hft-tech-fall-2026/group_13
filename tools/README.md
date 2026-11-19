# tools/ — the Strategy Studio integration seam

This is the bridge from our parsed IEX data to a strategy environment, built to
**not** depend on the custom vendor-compiled OneTick → Strategy Studio (SS)
adapter — the fragile piece we don't have. It proves the pipeline can feed SS's
documented text-tick path, and that the data survives that path losslessly.

```
  parsed CSVs ──► csv_to_text_tick ──► ss_feed (producer) ──► named FIFO ──► text_tick_reader (consumer)
                   (SS text-tick)         live stream                         rebuilds L2 book from bytes only
                                                                                          │
                                                                      reconciled vs a source book built
                                                                      straight from the CSVs — 0 mismatches
```

## Pieces
| File | Role |
|---|---|
| `csv_to_text_tick.py` | parsed CSV → SS text-tick format (`T` trades, `P` book). Output byte-identical to FIN556 group_01's, which loads in SS's `TextTickReader`. |
| `ss_feed.py` | producer: emits the merged, feed-ordered text-tick stream. |
| `text_tick_reader.py` | consumer: parses wire bytes back into typed ticks and rebuilds the L2 book (`DepthUpdateByPrice` semantics). Reads **only** the wire — never the CSVs. |
| `ss_feed_demo.py` | streams the feed over a real `os.mkfifo` pipe, reconciles replayed book vs source book at every checkpoint, reports throughput + ordering, and plots the two overlaid. |
| `tests/` | 11 unit tests: writer↔reader round-trip, book reconstruction, checkpoint-alignment regression. |

## Run it
```bash
python3 tools/ss_feed_demo.py          # defaults to ~/Documents/IEX_DATA/parsed/full, Nov 3 AAPL
python3 tools/ss_feed_demo.py TRD.csv PRL.csv OUT.png   # any parsed day/symbol
python3 tools/tests/test_text_tick_reader.py && python3 tools/tests/test_ss_feed_demo.py
```

## Latest result — IEX AAPL, 2026-11-03 (full day)
```
feed          113,197 text-tick lines (75,546 book / 37,651 trade) over a real named FIFO
integrity     produced == consumed: OK
ordering      seq monotonic non-decreasing: OK
checkpoints   book@replay == book@source: 151/151
final book    replay == source: OK
RESULT: 113,197 ticks, 151 checkpoints, 0 mismatches, order preserved.
```
Plot: `results/ss_feed_replay_AAPL_20261103.png` — replayed best bid/ask markers
land exactly on the source lines.

## Why this is the point (not the trading strategy)
The deliverable is the **pipeline**: raw capture → queryable/replayable → fed into
a strategy environment. This demonstrates the hardest, most vendor-specific link
— feeding SS — works over the documented format with **zero** custom adapter, and
proves the bytes are faithful end to end.

**Honesty note:** we don't have Strategy Studio itself, so `text_tick_reader.py`
is a faithful stand-in for its reader *in the documented format* (the one group_01
confirmed SS loads). We prove our output is well-formed and lossless in exactly
that format — not that SS executed it.

## Forward compatibility (W3, OneTick)
When OneTick access lands, only the **producer** changes: it queries OneTick and
emits the same text-tick lines instead of reading CSVs. The consumer and this
reconciliation harness become the acceptance test for the OneTick load path —
nothing here is throwaway.
