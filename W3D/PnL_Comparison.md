# W3 profit-target research comparison

Both strategies use the same AAPL replay window and execution rules.

| Metric | Baseline | Profit target |
| --- | ---: | ---: |
| Gross P&L | -28.39 | 9.91 |
| Net P&L | -28.674 | 9.874 |
| Costs | 0.284 | 0.036 |
| Fills | 17 | 4 |
| Max absolute inventory | 67 | 18 |
| Final inventory | 0 | 0 |

The profit trigger estimates liquidation at the current opposite best price, subtracts costs already paid and expected closing costs, and triggers at the chosen target. It cancels normal quotes, sends FLATTEN through the unchanged model, and stops new quoting for the session. It does not book estimated P&L as realized cash. Final P&L uses actual simulated fills.

Profit-exit unit checks: PASS: inclusive target, cost-aware target, mid-batch gating, stale gating, partial flatten and repricing.

10:30 restart net P&L: 5.5. 10:20 restart net P&L: -44.004.

The original fee, loss-limit, cap, ordering and execution rules are retained. These are same-day, model-dependent results. This is not evidence of reliable profitability on other days. Queue position and order-entry latency are not modeled.
