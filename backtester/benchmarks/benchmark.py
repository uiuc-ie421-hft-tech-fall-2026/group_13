"""Run from the repository root with Python 3.10+ and the parsed CSV directory."""
import argparse
import csv, sys, json, platform, hashlib
from bisect import bisect_right
from collections import Counter, deque
from pathlib import Path
from statistics import mean, median
from time import perf_counter as clock

ROOT = Path(__file__).resolve().parents[1]
from ..replay import run
from ..order_book import OrderBook
from ..replay.config import Config

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("data", type=Path)
parser.add_argument("--out", type=Path, default=ROOT/"results/benchmark_new")
args = parser.parse_args()
if not __debug__:
    parser.error("Run with assertions enabled")
OUT = args.out
OUT.mkdir(parents=True, exist_ok=False)
data = args.data
files = [data / f"20261103_{k}.csv" for k in ("trd", "prl")]
start, end = run.TRADE_START, run.END
horizons = (100, 1000, 5000)


def save(name, rows):
    with (OUT / name).open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def book_series(events):
    book = OrderBook()
    times, mids, distances = [], [], [[], []]
    for t, _, kind, *args in events:
        if kind != "PRL" or args[-1] != 1:
            if kind == "PRL":
                book.apply(*args[:-1])
            continue
        book.apply(*args[:-1])
        if t >= end:
            break
        b, a = book.best_bid(), book.best_ask()
        times.append(t)
        valid = b is not None and a is not None and b < a
        mids.append((b+a)/200 if valid else None)
        if valid and t >= start:
            for side, levels in enumerate((book.bids, book.asks)):
                prices = sorted(levels, reverse=side == 0)
                if len(prices) >= 5:
                    distances[side].append(abs(prices[4]-prices[0]))
    return times, mids, [dict(side=k, observations=len(v), mean_cents=mean(v),
                              median_cents=median(v)) for k,v in zip(("bid","ask"), distances)]


def measures(name, eng):
    s = run.summarize(eng)
    quotes = [f for f in eng.fills if f["kind"] == "QUOTE"]
    hit = len({f["order_id"] for f in quotes})
    submitted = sum(r[6] for r in eng.log if r[1:4:2] == ("SUBMIT","QUOTE"))
    dist, lots = Counter(), deque()
    last, q, held, closed, cash = start, 0, 0, 0, 0
    values = {h: [] for h in horizons}
    for f in eng.fills:
        t, qty = f["ts"], f["qty"]
        sign = 1 if f["side"] == "BUY" else -1
        dist[q] += t-last
        last = t
        q += sign*qty
        cash -= sign*qty*round(f["price"]*10000)
        assert abs(q) <= 100 and q == f["inventory_after"]
        while qty and lots and lots[0][0] != sign:
            n = min(qty, lots[0][1])
            held += n*(t-lots[0][2])
            closed += n
            lots[0][1] -= n
            qty -= n
            if not lots[0][1]:
                lots.popleft()
        if qty:
            lots.append([sign, qty, t])
        fills.append(dict(case=name, **f))
        for h in horizons:
            target = t+h*10**6
            i = bisect_right(times, target)-1
            mid = mids[i] if i >= 0 and target < end else None
            mark = None if mid is None else round(100*sign*(mid-f["price"]), 6)
            marks.append(dict(case=name, fill_id=f["fill_id"], kind=f["kind"], ms=h,
                              target_ns=target, book_ns=times[i] if i>=0 and target<end else None,
                              mid=mid, cents=mark))
            if mark is not None and f["kind"] == "QUOTE":
                values[h].append(mark)
    dist[q] += end-last
    assert cash == eng.cash and q == eng.inventory and not eng.orders
    assert eng.costs == sum(f["qty"] for f in eng.fills)*eng.cfg.cost_px4_per_share
    for inv, ns in sorted(dist.items()):
        inventory.append(dict(case=name, shares=inv, seconds=ns/1e9, fraction=ns/(end-start)))
    row = dict(case=name, **{k:s[k] for k in ("gross_pnl","costs","net_pnl","fills",
        "quote_fills","flatten_fills","max_abs_inventory","final_inventory","quote_submits",
        "quote_cancels","rejects")}, hit_orders=hit, passive_order_pct=100*hit/s["quote_submits"],
        passive_shares=sum(f["qty"] for f in quotes), submitted_shares=submitted,
        holding_s=held/closed/1e9 if closed else None,
        shutdown_inventory=sum((1 if f["side"]=="BUY" else -1)*f["qty"]
                               for f in eng.fills if f["ts"]<run.TRADE_STOP))
    for h,v in values.items():
        row[f"n_{h}ms"] = len(v)
        row[f"cents_{h}ms"] = mean(v) if v else None
    row["realized_spread_5s_cents"] = 2*mean(values[5000]) if values[5000] else None
    return row


cases = {"full5":Config(), "symmetric":Config(max_signal_ticks=0,max_inventory_ticks=0),
         "signal5":Config(max_inventory_ticks=0),
         **{f"full{n}":Config(imbalance_depth=n) for n in (1,3,10)}}
timings, fills, marks, inventory, rows = [], [], [], [], []
for trial in range(1, 6):
    t0 = clock()
    events = run.load_events(*files)
    t1 = clock()
    engine = run.replay(events)
    t2 = clock()
    timings.append(dict(trial=trial, load_sort_s=t1-t0, replay_s=t2-t1, total_s=t2-t0))
    if trial == 1:
        first = engine.fills
    assert engine.fills == first
with (ROOT/"results/replay/baseline/fills.csv").open() as fp:
    old = list(csv.DictReader(fp))
assert len(old)==len(first) and all(str(f[k])==r[k] for f,r in zip(first,old) for k in f)
times, mids, depth = book_series(events)
for name,cfg in cases.items():
    eng = engine if name=="full5" else run.replay(events,cfg)
    rows.append(measures(name,eng))
for filename,records in zip(("metrics","fills","markouts","inventory","depth","timings"),
                            (rows,fills,marks,inventory,depth,timings)):
    save(filename+".csv",records)
meta = dict(python=sys.version, os=platform.platform(), cpu=platform.processor(),
            events=dict(Counter(e[2] for e in events)),
            sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
(OUT/"environment.json").write_text(json.dumps(meta,indent=2))
