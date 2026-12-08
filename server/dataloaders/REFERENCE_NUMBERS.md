# Reference numbers — AAPL 2026-11-03 (for Will's W2/W3 queries + validation)

Ground-truth numbers for the example queries (#23) and the validation script (#24),
produced from the committed full parsed day via **OneTick-lite** (the local store
standing in for OneTick while access is blocked). When real OneTick comes up, the
same queries should reproduce these.

## Reference data (committed — `git pull` and it's here)

`server/dataloaders/example_data/iex_20261103/`
- `20261103_trd.csv.gz` — the full day of AAPL trades (this is the `20261103_trd.csv`
  your issue #24 asks me for). `gunzip -k` it, or read it with `gzip.open`.
- `20261103_prl.csv.gz` — the full day of price-level updates.

Columns (trd): capture time, send time, message ID, IEX event time, `T`, symbol,
size, price, trade ID, sale condition. Times are **nanoseconds since 1970 (UTC)**.

## Verified counts (what #23 checks against)

| series | count |
|---|---|
| trades (`T`) | **37,651** |
| PRL updates | **75,546** |

## Aggregates

| window | trades | VWAP | volume |
|---|---|---|---|
| full day | 37,651 | **330.523611** | 1,814,925 |
| 10:00–10:15 ET (#24 window) | **1,745** | 332.660354 | 82,746 |

- first trade: ts `1793711378530599936`, price `325.33`, size `67`
- last trade:  ts `1793742638324989952`, price `330.58`, size `80`
- 10:00–10:15 window in ns: start `1793718000000000000`, end `1793718900000000000`

## ⏱ Timestamp note (the 37 s offset in your #24)

OneTick-lite loads and buckets on **Packet Capture Time** (the capture clock), the
same column the OneTick load uses (`format.cfg time_index=0`). The capture clock runs
~**37 s ahead** of IEX's event time. So:
- If you query/plot on capture time on both sides, they line up (no shift).
- If one series uses IEX event time and the other capture time, you'll see the ~37 s
  shift — that's expected, not a bug.

## Run the three example queries against OneTick-lite (today, no OneTick)

```python
# run from the repo root
import sys; sys.path.insert(0, "server/dataloaders")
import onetick_lite as otl
from datetime import datetime, timezone, timedelta
et = timezone(timedelta(hours=-5)); BIG = 2**63 - 1
d = "server/dataloaders/example_data/iex_20261103/"
con = otl.load_day(d + "20261103_trd.csv.gz", d + "20261103_prl.csv.gz")

# #1 Trades (T) for IEX::AAPL
trades = otl.query_trades(con, "AAPL", 0, BIG)            # -> 37,651 rows
# #2 Price levels (PRL)
prl = otl.query_prl(con, "AAPL", 0, BIG)                  # -> 75,546 rows
# #3 Aggregate (VWAP)
print(otl.query_vwap(con, "AAPL", 0, BIG))               # vwap 330.523611, volume 1,814,925

# the #24 window:
w0 = datetime(2026,11,3,10,0,tzinfo=et); w1 = datetime(2026,11,3,10,15,tzinfo=et)
print(len(otl.query_trades(con, "AAPL", w0, w1)))        # -> 1,745
```

Each query returns a list of dict rows (`TIMESTAMP` is epoch ns), so plotting /
diffing against the parsed CSV is a direct comparison. When OneTick is live, swap
`onetick_lite` for the `onetick.query` path — same numbers.
