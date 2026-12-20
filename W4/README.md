# AAPL benchmark | IEX, November 3, 2026

The five-level strategy lost **$28.674 net** on 17 simulated fills. It stayed within the 100-share cap and ended flat. All five replays matched the 17 archived W3D fills field by field. The loss limit stopped new quotes at 10:08:35.381 ET, so the one-hour replay contains fewer than nine minutes of active trading.

## Replay and order-book validation

**PASS.** The replay reached 11:00 ET with zero open orders. A separate full-file audit applied all 75,546 PRL rows and compared both price-to-size maps against a second reconstruction after every row. Both used the same source feed. There was no external reference book.

The 16,029 partial rows (Flag 0) updated the book without triggering a crossing check. Of 59,517 completed updates (Flag 1), 57,301 had both sides present. No completed two-sided book was locked or crossed. Price-level, best-price and depth mismatches were all zero. No batch was left open. See the [check table](../W3D/order_book_validation_summary.csv) and [audit method](../W3D/order_book_checks.json).

## Baseline results

| Measure | Observed |
|---|---:|
| Gross P&L / costs / net P&L (USD) | −28.390 / 0.284 / −28.674 |
| Passive / flatten fills | 14 / 3 |
| Buy / sell volume | 142 / 142 shares |
| Passive orders with any fill / submitted | 14 / 81 (17.28%) |
| Passive shares filled / submitted | 217 / 1,620 (13.40%) |
| Passive share of fill events | 14 / 17 (82.35%) |
| Quote submissions / cancellations / rejects | 81 / 74 / 0 |
| Lowest / highest inventory | −67 / +38 shares |
| Maximum absolute inventory | 67 shares |
| Inventory at 10:59:30 / 11:00 ET | 0 / 0 shares |
| Time flat / short / long | 90.28% / 8.51% / 1.21% ([details](results/inventory.csv)) |
| Mean FIFO holding time per closed share | 54.891 s |

Inventory was zero for 90.28% of the hour, including the period after liquidation. At the halt the strategy was short 67 shares. With a 30-cent spread, the risk check used the recent trade and measured −$31.177 against the −$25 threshold after one second of confirmation. Mid-marked net P&L then was −$21.797. The last flatten fill arrived at 10:08:39.094 ET. Confirmation and separate flatten executions allow losses beyond the threshold. See the [original run summary](../W3D/baseline/summary.json).

**Risk convention.** Week 1 describes a mid-marked loss trigger. To reproduce W3, this benchmark retains its one-second breach confirmation and uses a trade no more than 30 seconds old when the spread exceeds five ticks or the book is invalid, falling back to the latest valid midpoint. Reported P&L remains mid-marked. This choice can change the halt time and resulting fills.

## What happened after passive fills?

| Horizon | Mean signed markout (cents/share) | Fills | Books older than 1 s |
|---|---:|---:|---:|
| 100 ms | −10.107 | 14 | 0 |
| 1 s | −9.750 | 14 | 0 |
| 5 s | −3.107 | 14 | 4 |

For buys, subtract the fill price from the future midpoint. For sells, reverse the subtraction. Use the last complete IEX book at or before the target time, excluding invalid books and targets outside the session. Each passive fill has equal weight. Flatten fills are recorded separately in [markouts.csv](results/markouts.csv). The five-second realized spread, defined here as twice the mean signed markout, was **−6.214 cents/share** before costs.

The negative averages indicate unfavorable prices relative to subsequent midpoints. The five-second estimate includes four older snapshots. The one-second stale-book gate controls new quoting only. A single venue, wide spreads and 14 passive fills limit what we can infer about adverse selection or expected returns.

## Strategy comparisons

| Quoting rule | Net USD | Fills | Passive order fill rate | Peak absolute shares |
|---|---:|---:|---:|---:|
| Symmetric around mid | −26.430 | 21 | 22.08% | 100 |
| Five-level imbalance only | −28.674 | 17 | 17.50% | 67 |
| Imbalance + inventory, N=5 | −28.674 | 17 | 17.28% | 67 |
| Same, N=1 | −28.674 | 17 | 16.87% | 67 |
| Same, N=3 | −27.562 | 12 | 18.33% | 44 |
| Same, N=10 | −28.674 | 17 | 17.28% | 67 |

Symmetric quoting lost $2.244 less than the baseline but reached the inventory cap. Adding inventory skew to five-level imbalance left net P&L unchanged. Among the four depth settings, N=3 had the smallest peak position. All six runs ended flat. The fixed benchmark remains N=5. The separate W3 profit-target experiment changes the exit rule and is excluded.

Across 12,408 complete two-sided in-session updates with five levels on each side, mean distance from best to fifth was 131.18 cents on bids and 99.68 cents on asks. Medians were 122 and 66 cents. These are update-weighted distances, not bid-ask spreads.

## Runtime and reproduction

| Stage | Median seconds | Range over five runs |
|---|---:|---:|
| Read parsed CSVs and sort | 1.030 | 0.990–1.074 |
| Replay with strategy and simulated execution | 0.889 | 0.877–0.951 |
| Combined wall time | 1.932 | 1.879–1.981 |

Each trial reloads both files in one Python process. Combined times are measured per trial. Timings exclude raw capture parsing, analysis, file export and plotting. OS caching may affect repeated reads. See [trials](results/timings.csv) and [environment and input hashes](results/environment.json).

From the repository root, pass the directory containing 20261103_trd.csv and 20261103_prl.csv. Use Python 3.10+ with assertions enabled. No third-party dependencies are required.

~~~powershell
python W4/benchmark.py "data"
~~~

The [script](benchmark.py) uses the [W3D harness](../W3D/backtester/run.py) and [Week 1 specification](../strategystudio/Week1StrategySpec.md). It processes 32,198 PRL updates and 18,386 trade prints including pre-window book construction. Trading starts at 10:00 ET, scheduled shutdown is 10:59:30 and replay ends at 11:00. Orders fill at their limits when a print reaches or passes the limit, capped by print volume and remaining size. Costs are $0.001/share. The simulation assumes zero cancel latency and does not model queue position.

The primary passive rate counts distinct QUOTE orders filled at least once, divided by accepted QUOTE submissions. Partial fills count once per order. The spec gives no denominator or realized-spread horizon, so both choices are explicit here. [Metrics](results/metrics.csv), [fills](results/fills.csv) and [depth](results/depth.csv) support the comparisons. The script checks cash, costs, positions, open orders and baseline fill consistency. Re-running replaces the generated tables. Runtime varies by machine.
