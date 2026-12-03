# November 3 AAPL validation results

## Order-book consistency

The supplied PRL file contains 75,546 rows. `Flag` boundaries combine them into
59,517 logical updates. The validator applied every row and checked the book at
the end of each logical update.

| Check | Result |
| --- | ---: |
| Missing required fields | 0 |
| Record-type/size mismatches | 0 |
| Source-to-book reconciliation failures | 0 |
| Deletes of absent levels | 0 |
| Locked completed states | 0 |
| Crossed completed states | 0 |
| Unfinished PRL batches | 0 |
| Maximum active bid + ask levels | 76 |
| Final active levels after the closing flush | 0 |

The result is `PASS`. There were 57,301 completed two-sided states over the
full file. The first two-sided state was at 13:29:37.393708349 UTC; the last was
at 21:00:00.000275184 UTC.

During the strategy's 15:00:00–16:00:00 UTC analysis window, 12,408 completed
states were two-sided. The IEX-only spread had a median of $0.19, a mean of
$0.341, and a 95th percentile of about $1.15. This is not the consolidated
NBBO. The frozen five-cent risk limit intentionally suppresses quoting during
many wide IEX states.

The median distance from the best price to level 5 was $1.22 on the bid and
$0.66 on the ask. These large distances confirm the Week 1 warning that the
fifth IEX level can be far from the touch and support the planned 1/3/5/10-level
robustness check.

## End-to-end callback replay

The smoke test replays all source events needed to establish the book, then
stops at the frozen 16:00:00 UTC session end.

| Result | Value |
| --- | ---: |
| Merged events processed | 50,584 |
| PRL rows sent to `on_book_update` | 32,198 |
| Trades sent to `on_trade` | 18,386 |
| Timer callbacks | 203 |
| Desired `QUOTE` intents | 651 |
| `CANCEL_ALL` intents | 278 |
| Passive-price violations in emitted quotes | 0 |
| Order-size violations in emitted quotes | 0 |
| Final skeleton inventory without a fill model | 0 |

The first eligible quote was produced at 15:02:42.095709750 UTC, when the book
first satisfied the configured safety checks in the replay. The desired quote
state emitted `CANCEL_ALL` at exactly 15:59:30 UTC as the shutdown window began.
While a desired quote was active, the maximum interval to the next quote or
cancel intent was 500 ms.

The measured replay rate in the saved run was about 28,100 merged events per second.
This is a smoke-test observation, not a controlled performance benchmark.

## Tests

Twenty-one unit/integration tests pass. They cover:

- global replay ordering;
- exact parsing of half-cent trade prices;
- duplicate message-ID rejection across streams;
- PRL batch completion semantics;
- crossed completed-state detection;
- empty/wrong-symbol false-pass prevention;
- passive quote calculation;
- risk-increasing quote suppression at the filled-inventory limit;
- duplicate-fill protection;
- persistent loss-limit halting;
- fresh quote reconciliation after a fill;
- stale/shutdown fills cancelling still-working desired quotes;
- deferral while a PRL batch remains open;
- timer-driven stale-book cancellation;
- shutdown flatten intent generation;
- late fills and rejected liquidation reissuing residual flatten intents; and
- both callbacks running end to end.

## Remaining integration item

No fill or fee model was supplied. The reports therefore do not claim fills,
P&L, realized spread, markouts, or holding time. Asher's harness must translate
the quote intents into cancel/ack/new-order state, simulate fills, and call the
provided `on_fill` and `on_pnl` hooks. A pairing session is still required to
confirm that interface.

The order-book `PASS` is a structural PRL consistency result. No independent
reference BBO or golden order-book file was supplied, so external book-accuracy
comparison remains outside this run.

