# IE 421 Group 13 | AAPL strategy and lightweight backtest

**[Read the benchmark report](W4/README.md)** · [Validation summary](W3D/order_book_validation_summary.csv) · [Week 1 specification](strategystudio/Week1StrategySpec.md)

On November 3, 2026, the five-level strategy recorded 17 simulated fills, lost $28.674 after costs and finished flat. Maximum absolute inventory was 67 shares. The full-file PRL audit found no completed locked or crossed books and no mismatched price levels.

![IEX AAPL price, fills, inventory and P&L](W3D/baseline/backtest_AAPL_20261103.png)

## Evidence

| Question | Files |
|---|---|
| Did the replay finish and liquidate? | [Replay checks](W3D/comparison.json), [orders](W3D/baseline/orders.csv), [fills](W3D/baseline/fills.csv), [inventory and P&L](W3D/baseline/inventory_pnl.csv) |
| Did the book agree with the PRL stream? | [Audit](W3D/order_book_checks.json), [exceptions](W3D/order_book_anomalies.csv). The exceptions file has only a header when all checks pass. |
| How sensitive were results to the quoting rule and depth? | [Six configurations](W4/results/metrics.csv), [signed markouts](W4/results/markouts.csv), [five timing trials](W4/results/timings.csv) |
| What changed with a profit exit? | [Profit-Target Strategy Comparison](W4/README.md#profit-target-strategy-comparison) · [Run details](W3D/PnL_Comparison.md) |

## Reproduce and verify

Use Python 3.10 or later. From the directory containing W3D and W4, run the following command with the path to the original parsed AAPL files. The two market-data inputs are external. The repository's five-minute samples do not cover this replay.

~~~bash
python W4/verify.py "path/to/data"
~~~

The input directory must contain **20261103_trd.csv** and **20261103_prl.csv**. The verifier checks their [SHA-256 hashes](W4/results/environment.json), rebuilds the four W3 runs and full book audit, and runs the six W4 configurations. It compares the regenerated data with the submitted files in a temporary directory. It prints PASS on success and exits with an error on a mismatch. Timings and image files are machine-dependent. Matplotlib is optional for regenerating figures. All reported tables can be checked using only the Python standard library.

To retain fresh output, choose unused output directories and run each stage separately.

~~~bash
python W3D/W3D_AAPL.py --trades data/20261103_trd.csv --book data/20261103_prl.csv --out replay_new
python W4/benchmark.py data --out benchmark_new
~~~
