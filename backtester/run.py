"""Run the market-making backtest on parsed IEX AAPL data and chart results.

Usage:
    python3 backtester/run.py [TRD_CSV] [PRL_CSV] [OUT_PNG]
"""
from __future__ import annotations
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from datetime import datetime, timezone, timedelta
from engine import Engine

ET = timezone(timedelta(hours=-5))  # EST on 2026-11-03
TRADE_START = int(datetime(2026, 11, 3, 10, 0, 0, tzinfo=ET).timestamp() * 1e9)
TRADE_STOP = int(datetime(2026, 11, 3, 10, 59, 30, tzinfo=ET).timestamp() * 1e9)
END = int(datetime(2026, 11, 3, 11, 0, 0, tzinfo=ET).timestamp() * 1e9)
WARMUP_START = int(datetime(2026, 11, 3, 9, 55, 0, tzinfo=ET).timestamp() * 1e9)


def load_events(trd_csv, prl_csv):
    trd = pd.read_csv(trd_csv)
    prl = pd.read_csv(prl_csv)
    events = []
    for _, r in prl.iterrows():
        ts = int(r["Send Time"])
        if ts > END:
            continue
        events.append((ts, 0, "PRL", int(r["ASK"]), float(r["Price"]),
                       int(r["Size"]), str(r["Record Type"])))
    for _, r in trd.iterrows():
        ts = int(r["Send Time"])
        if ts > END:
            continue
        events.append((ts, 1, "T", 0, float(r["Price"]), int(r["Size"]), ""))
    events.sort(key=lambda e: (e[0], e[1]))  # book updates before trades at same ts
    return events


def run(trd_csv, prl_csv):
    events = load_events(trd_csv, prl_csv)
    eng = Engine(trade_start_ns=TRADE_START, trade_stop_ns=TRADE_STOP, end_ns=END)
    flattened = False
    for ts, _prio, kind, is_ask, price, size, rectype in events:
        if not flattened and ts >= TRADE_STOP:
            eng.flatten(TRADE_STOP)
            flattened = True
        if kind == "PRL":
            eng.on_prl(ts, is_ask, price, size, rectype)
        else:
            eng.on_trade(ts, price, size)
    if not flattened:
        eng.flatten(TRADE_STOP)
    return eng


def metrics(eng: Engine):
    fills = [f for f in eng.fills if "FLATTEN" not in f[1]]
    buys = [f for f in fills if f[1] == "BUY"]
    sells = [f for f in fills if f[1] == "SELL"]
    invs = [h[1] for h in eng.history] or [0]
    return {
        "final_pnl": round(eng.cash, 2),
        "total_fills": len(fills),
        "buy_fills": len(buys),
        "sell_fills": len(sells),
        "shares_bought": sum(f[3] for f in buys),
        "shares_sold": sum(f[3] for f in sells),
        "max_long": max(invs),
        "max_short": min(invs),
        "max_abs_inventory": max(abs(min(invs)), abs(max(invs))),
        "halted_on_loss_limit": eng.halted,
    }


def chart(eng: Engine, out_png: str, m: dict):
    hist = eng.history
    if not hist:
        print("no history to chart"); return
    t0 = hist[0][0]
    mins = [(h[0] - t0) / 6e10 for h in hist]  # minutes since trade start
    inv = [h[1] for h in hist]
    pnl = [h[2] for h in hist]
    mid = [h[3] for h in hist]
    mins_m = [x for x, mm in zip(mins, mid) if mm is not None]
    mid_m = [mm for mm in mid if mm is not None]

    # halt time (first pnl <= -25)
    halt_min = None
    for h in hist:
        if h[2] <= -25:
            halt_min = (h[0] - t0) / 6e10; break

    fig, ax = plt.subplots(3, 1, figsize=(11, 9.5), sharex=True,
                           gridspec_kw={"height_ratios": [2, 1, 1.4]})
    fig.suptitle("Group 13 — IEX AAPL 2026-11-03 · inventory-aware market making\n"
                 "lightweight backtester (no Strategy Studio / OneTick)",
                 fontsize=13, fontweight="bold")

    def mark(a):
        if halt_min is not None:
            a.axvline(halt_min, color="#d73027", ls="--", lw=0.9, alpha=0.7)

    # Panel 1: mid price with fills
    ax[0].plot(mins_m, mid_m, color="#555", lw=0.8, label="IEX mid")
    buys = [(f[0], f[2]) for f in eng.fills if f[1] == "BUY"]
    sells = [(f[0], f[2]) for f in eng.fills if f[1] == "SELL"]
    if buys:
        ax[0].scatter([(t - t0) / 6e10 for t, _ in buys], [p for _, p in buys],
                      c="#1a9850", s=36, label="our buys", zorder=3, edgecolor="k", linewidth=0.3)
    if sells:
        ax[0].scatter([(t - t0) / 6e10 for t, _ in sells], [p for _, p in sells],
                      c="#d73027", s=36, label="our sells", zorder=3, edgecolor="k", linewidth=0.3)
    ax[0].set_ylabel("price ($)")
    ax[0].legend(loc="upper right", fontsize=8)
    ax[0].set_title("IEX mid price and our passive fills", fontsize=10, loc="left")
    mark(ax[0])

    ax[1].plot(mins, inv, color="#4575b4", lw=1)
    ax[1].axhline(100, color="grey", ls=":", lw=0.8)
    ax[1].axhline(-100, color="grey", ls=":", lw=0.8)
    ax[1].axhline(0, color="black", lw=0.5)
    ax[1].set_ylabel("inventory\n(shares)")
    ax[1].set_title("Inventory (hard cap +/-100 held; stuck long after halt)", fontsize=10, loc="left")
    mark(ax[1])

    ax[2].plot(mins, pnl, color="#542788", lw=1.2)
    ax[2].axhline(0, color="black", lw=0.5)
    ax[2].axhline(-25, color="#d73027", ls=":", lw=0.8, label="risk limit -$25")
    ax[2].set_ylabel("P&L ($)")
    ax[2].set_xlabel("minutes after 10:00 ET")
    ax[2].legend(loc="lower left", fontsize=8)
    ax[2].set_title(f"Mark-to-mid P&L  (final ${m['final_pnl']}, "
                    f"{m['total_fills']} fills, max |inv| {m['max_abs_inventory']}, "
                    f"halted on risk limit)", fontsize=10, loc="left")
    mark(ax[2])
    if halt_min is not None:
        ax[2].annotate("risk halt", xy=(halt_min, -25),
                       xytext=(halt_min + 3, -60), fontsize=8, color="#d73027",
                       arrowprops=dict(arrowstyle="->", color="#d73027"))

    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(out_png, dpi=140)
    print("chart ->", out_png)


if __name__ == "__main__":
    base = os.path.expanduser("~/Documents/IEX_DATA/parsed/full")
    trd = sys.argv[1] if len(sys.argv) > 1 else f"{base}/20261103_trd.csv"
    prl = sys.argv[2] if len(sys.argv) > 2 else f"{base}/20261103_prl.csv"
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "results",
        "backtest_AAPL_20261103.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    print("loading events ...")
    eng = run(trd, prl)
    m = metrics(eng)
    print("\n=== Backtest results: IEX AAPL 2026-11-03, 10:00-11:00 ET ===")
    for k, v in m.items():
        print(f"  {k:22s} {v}")
    chart(eng, out, m)
