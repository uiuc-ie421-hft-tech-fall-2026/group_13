"""Run the strategy on parsed IEX AAPL data; write fills, orders, inventory/P&L.

Usage:
    python backtester/run.py [TRD_CSV PRL_CSV [OUT_DIR]]
Without arguments, CSVs are looked up in $IEX_DATA_DIR
(default ~/Documents/IEX_DATA/parsed/full).
"""
from __future__ import annotations
import csv, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collections import Counter
from datetime import datetime, timezone, timedelta
from config import Config
from engine import Engine

HERE = os.path.dirname(os.path.abspath(__file__))
ET = timezone(timedelta(hours=-5))  # EST on 2026-11-03
BASELINE_W2 = {"pnl": -135.30, "fills": 10, "max_abs_inventory": 40}


def et_ns(h, m, s=0):
    return int(datetime(2026, 11, 3, h, m, s, tzinfo=ET).timestamp()) * 10**9


TRADE_START, TRADE_STOP, END = et_ns(10, 0), et_ns(10, 59, 30), et_ns(11, 0)


def et_str(ns):
    return datetime.fromtimestamp(ns // 10**9, ET).strftime("%H:%M:%S") + f".{ns % 10**9:09d}"


def load_events(trd_csv, prl_csv, end=END):
    """Events ordered by (Raw Timestamp, Message ID), integer prices."""
    events = []
    with open(prl_csv, newline="") as f:
        for r in csv.DictReader(f):
            ts = int(r["Raw Timestamp"])
            if ts > end:
                continue
            px4 = round(float(r["Price"]) * 10000)
            if px4 % 100:
                raise ValueError(f"book price not on a cent: {r['Price']}")
            events.append((ts, int(r["Message ID"]), "PRL", int(r["ASK"]), px4 // 100,
                           int(r["Size"]), r["Record Type"], int(r["Flag"])))
    with open(trd_csv, newline="") as f:
        for r in csv.DictReader(f):
            ts = int(r["Raw Timestamp"])
            if ts <= end:
                events.append((ts, int(r["Message ID"]), "T", round(float(r["Price"]) * 10000),
                               int(r["Size"])))
    events.sort(key=lambda e: e[:2])
    return events


def replay(events, cfg=Config()):
    eng = Engine(TRADE_START, TRADE_STOP, END, cfg)
    for e in events:
        if e[2] == "PRL":
            eng.on_prl(e[0], *e[3:])
        else:
            eng.on_trade(e[0], *e[3:])
    eng.advance(END)
    return eng


def summarize(eng):
    quotes = [f for f in eng.fills if f["kind"] == "QUOTE"]
    flat = [f for f in eng.fills if f["kind"] == "FLATTEN"]
    inv = [0] + [f["inventory_after"] for f in eng.fills]
    ev = Counter((r[1], r[3]) for r in eng.log)
    return {
        "gross_pnl": eng.gross() / 1e4, "costs": eng.costs / 1e4, "net_pnl": eng.net() / 1e4,
        "realized_net_pnl": (eng.realized - eng.costs) / 1e4,
        "min_net_pnl": min((h[2] for h in eng.history), default=0) / 1e4,
        "fills": len(eng.fills), "quote_fills": len(quotes), "flatten_fills": len(flat),
        "shares_bought": sum(f["qty"] for f in eng.fills if f["side"] == "BUY"),
        "shares_sold": sum(f["qty"] for f in eng.fills if f["side"] == "SELL"),
        "max_long": max(inv), "max_short": min(inv),
        "max_abs_inventory": max(map(abs, inv)), "final_inventory": eng.inventory,
        "residual_inventory": eng.residual,
        "halt": None if not eng.halt else {**eng.halt, "time_et": et_str(eng.halt["ts"]),
                                             "breach_since_et": et_str(eng.halt["breach_since"])},
        "flatten_done_et": et_str(flat[-1]["ts"]) if flat and not eng.inventory else None,
        "quote_submits": ev["SUBMIT", "QUOTE"], "quote_cancels": ev["CANCEL", "QUOTE"],
        "flatten_submits": ev["SUBMIT", "FLATTEN"],
        "rejects": ev["REJECT", "QUOTE"] + ev["REJECT", "FLATTEN"],
        "quote_cancel_reasons": dict(eng.reasons),
    }


def write_outputs(eng, summary, out):
    os.makedirs(out, exist_ok=True)

    def dump(name, header, rows):
        with open(os.path.join(out, name), "w", newline="") as f:
            w = csv.writer(f); w.writerow(header); w.writerows(rows)
    keys = ["fill_id", "ts", "side", "kind", "price", "qty", "order_id", "trade_print",
            "inventory_after", "mid"]
    dump("fills.csv", ["time_et"] + keys, [[et_str(f["ts"])] + [f[k] for k in keys] for f in eng.fills])
    dump("inventory_pnl.csv", ["time_et", "ts", "inventory", "net_pnl_mid", "gross_pnl_mid",
          "realized_net_pnl", "loss_check_pnl", "mid"],
         [[et_str(t), t, i, p / 1e4, g / 1e4, r / 1e4, lp / 1e4, m / 200]
          for t, i, p, r, m, g, lp in eng.history])
    dump("orders.csv", ["time_et", "ts", "event", "order_id", "kind", "side", "price", "size", "note"],
         [[et_str(r[0]), *r[:5], r[5] / 100 if r[5] != "" else "", *r[6:]] for r in eng.log])
    with open(os.path.join(out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)


def chart(eng, out_png, s):
    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams["axes.unicode_minus"] = False
    import matplotlib.pyplot as plt
    mins = lambda ns: (ns - TRADE_START) / 6e10
    x = [mins(h[0]) for h in eng.history]
    fig, ax = plt.subplots(3, 1, figsize=(11, 9), sharex=True)
    fig.suptitle("IEX AAPL 2026-11-03: Week 1 strategy under agreed conventions")
    ax[0].plot(x, [h[4] / 200 for h in eng.history], color="#555555", lw=.8, label="IEX mid")
    for side, c, mk in (("BUY", "#2166ac", "^"), ("SELL", "#b2182b", "v")):
        for kind, edge in (("QUOTE", "none"), ("FLATTEN", "black")):
            f = [z for z in eng.fills if z["side"] == side and z["kind"] == kind]
            if f:
                ax[0].scatter([mins(z["ts"]) for z in f], [z["price"] for z in f], c=c, marker=mk,
                              s=28, edgecolors=edge, zorder=3, label=f"{side} {kind}")
    ax[0].set_ylabel("price ($)"); ax[0].legend(fontsize=8)
    ax[1].step(x, [h[1] for h in eng.history], where="post", color="#2166ac")
    for y in (100, -100):
        ax[1].axhline(y, color="grey", ls=":")
    ax[1].set_ylabel("inventory (shares)")
    ax[2].step(x, [h[2] / 1e4 for h in eng.history], where="post", color="#542788")
    ax[2].axhline(-25, color="#b2182b", ls=":", label="loss limit")
    ax[2].step(x, [h[6] / 1e4 for h in eng.history], where="post", color="#e08214", lw=.8,
               label="P&L used by loss check")
    ax[2].set_ylabel("net P&L ($)"); ax[2].set_xlabel("minutes after 10:00 ET"); ax[2].legend(fontsize=8)
    if eng.halt:
        for a in ax:
            a.axvline(mins(eng.halt["ts"]), color="#b2182b", ls="--", lw=.8)
    fig.tight_layout()
    fig.savefig(out_png, dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    base = os.environ.get("IEX_DATA_DIR", os.path.expanduser("~/Documents/IEX_DATA/parsed/full"))
    trd = sys.argv[1] if len(sys.argv) > 1 else os.path.join(base, "20261103_trd.csv")
    prl = sys.argv[2] if len(sys.argv) > 2 else os.path.join(base, "20261103_prl.csv")
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, "results", "w3")
    eng = replay(load_events(trd, prl))
    s = summarize(eng)
    write_outputs(eng, s, out)
    print(json.dumps(s, indent=2))
    print("W2 baseline:", BASELINE_W2)
    try:
        chart(eng, os.path.join(out, "backtest_AAPL_20261103.png"), s)
    except ImportError:
        print("matplotlib not installed: chart skipped")
