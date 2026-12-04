"""Live Strategy Studio feed replay + lossless round-trip validation.

Streams our parsed IEX data through a real named pipe (FIFO) in Strategy Studio
text-tick format and proves the data survives the path losslessly and in order:

    parsed CSVs -> text-tick producer (thread) -> named FIFO -> consumer
                                                                   |
                              rebuilds the L2 book from wire bytes only
                                                                   |
                                                                   v
                  reconciled against a source book built straight from the CSVs

A match at every checkpoint means the integration feed Strategy Studio consumes
(TextTickReader / DepthUpdateByPrice) is lossless and order-preserving — with no
OneTick -> SS vendor-compiled adapter anywhere in the path.

Usage:
    python3 tools/ss_feed_demo.py [TRD_CSV] [PRL_CSV] [OUT_PNG]
"""
from __future__ import annotations
import os
import sys
import csv
import time
import shutil
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backtester"))
from ss_feed import feed_lines                       # noqa: E402
from text_tick_reader import TextTickReader, BookTick  # noqa: E402
from order_book import OrderBook                       # noqa: E402

CHECKPOINT_EVERY = 500   # book (P) ticks between reconciliation checkpoints


def book_snapshot(book: OrderBook):
    """Full level maps + best bid/ask — the strongest thing to compare."""
    return (dict(book.bids), dict(book.asks), book.best_bid(), book.best_ask())


def build_source_snapshots(prl_csv: str, every: int):
    """Ground truth, built WITHOUT the text-tick format: apply PRL rows in feed
    order (by Message ID) straight to an OrderBook, snapshotting every `every`."""
    rows = []
    with open(prl_csv, newline="") as f:
        for r in csv.DictReader(f):
            rows.append((int(r["Message ID"]), int(r["ASK"]), float(r["Price"]),
                         int(r["Size"]), r["Record Type"]))
    rows.sort(key=lambda x: x[0])
    book = OrderBook()
    snaps = []
    for i, (_seq, ask, price, size, rt) in enumerate(rows, 1):
        book.apply(ask, price, size, rt)
        if i % every == 0:
            snaps.append(book_snapshot(book))
    return snaps, book_snapshot(book), len(rows)


def reconcile_stream(line_iter, src_snaps, every):
    """Consume text-tick lines, rebuild the book from wire bytes only, and
    snapshot at each checkpoint. Pure (no FIFO/threads) so it is unit-testable.

    Checkpoints are taken ONLY on the book tick that reaches a new multiple of
    `every`; a trade arriving while n_book already sits on a multiple must not
    trigger a duplicate snapshot, which would shift checkpoint alignment.
    """
    reader = TextTickReader()
    rep_snaps, chart = [], []
    seq_monotonic, last_seq, n_consumed = True, -1, 0
    for ln in line_iter:
        ev = reader.feed(ln)
        if ev is None:
            continue
        n_consumed += 1
        if ev.seq < last_seq:
            seq_monotonic = False
        last_seq = ev.seq
        if (isinstance(ev, BookTick) and reader.n_book % every == 0
                and len(rep_snaps) < len(src_snaps)):
            snap = book_snapshot(reader.book)
            s = src_snaps[len(rep_snaps)]
            rep_snaps.append(snap)
            chart.append((ev.source_ns, s[2], s[3], snap[2], snap[3]))
    return reader, rep_snaps, chart, seq_monotonic, n_consumed


def run_demo(trd_csv: str, prl_csv: str):
    print("building source reference (direct from CSV, no text-tick) ...")
    src_snaps, src_final, n_prl = build_source_snapshots(prl_csv, CHECKPOINT_EVERY)

    print("serializing feed to Strategy Studio text-tick format ...")
    lines = list(feed_lines(trd_csv, prl_csv))
    n_lines = len(lines)
    n_trd = n_lines - n_prl

    fifo_dir = tempfile.mkdtemp(prefix="ssfeed_")
    fifo = os.path.join(fifo_dir, "iex_deep.fifo")
    os.mkfifo(fifo)

    pstats = {}

    def producer():
        t0 = time.perf_counter()
        try:
            with open(fifo, "w") as w:
                for ln in lines:
                    w.write(ln + "\n")
            pstats["written"] = len(lines)
        except Exception as e:                 # surface it instead of dying silently
            pstats["error"] = repr(e)          # (and the `with` still closes the write
        finally:                               # end, so the consumer unblocks on EOF)
            pstats["elapsed"] = time.perf_counter() - t0

    th = threading.Thread(target=producer, daemon=True)
    th.start()

    # ---- consumer: rebuild book from FIFO bytes only --------------------------
    print(f"streaming {n_lines:,} ticks through named FIFO ...")
    t0 = time.perf_counter()
    with open(fifo, "r") as rfh:
        reader, rep_snaps, chart, seq_monotonic, n_consumed = reconcile_stream(
            rfh, src_snaps, CHECKPOINT_EVERY)
    c_elapsed = time.perf_counter() - t0
    th.join()
    if pstats.get("error"):                    # don't report a false pass over a
        raise RuntimeError(f"producer thread failed: {pstats['error']}")  # half-fed stream
    rep_final = book_snapshot(reader.book)
    shutil.rmtree(fifo_dir, ignore_errors=True)

    # ---- reconcile ------------------------------------------------------------
    # Count over the FULL source checkpoint list: a replay checkpoint that is
    # missing (consumer produced fewer than source) counts as a mismatch, so a
    # short/truncated stream can't hide behind zip() stopping at the shorter list.
    mismatches = sum(1 for k in range(len(src_snaps))
                     if k >= len(rep_snaps)
                     or src_snaps[k][0] != rep_snaps[k][0]
                     or src_snaps[k][1] != rep_snaps[k][1])
    final_ok = src_final[0] == rep_final[0] and src_final[1] == rep_final[1]

    stats = {
        "n_lines": n_lines, "n_prl": n_prl, "n_trd": n_trd,
        "produced": pstats.get("written"), "consumed": n_consumed,
        "p_elapsed": pstats.get("elapsed", 0.0), "c_elapsed": c_elapsed,
        "checkpoints": len(src_snaps), "rep_checkpoints": len(rep_snaps),
        "mismatches": mismatches,
        "seq_monotonic": seq_monotonic, "final_ok": final_ok,
    }
    return stats, chart


def report(s: dict):
    rate = (s["consumed"] / s["c_elapsed"]) if s["c_elapsed"] else 0.0
    rate_str = f"{rate/1e6:.2f} M" if rate >= 1e6 else f"{rate/1e3:.0f} k"
    ok = lambda b: "OK" if b else "FAIL"
    print("\n=== Strategy Studio feed replay — lossless round-trip validation ===")
    print(f"  feed          {s['n_lines']:,} text-tick lines "
          f"({s['n_prl']:,} book / {s['n_trd']:,} trade) over a real named FIFO")
    print(f"  produced      {s['produced']:,} lines in {s['p_elapsed']*1000:,.0f} ms")
    print(f"  consumed      {s['consumed']:,} lines in {s['c_elapsed']*1000:,.0f} ms"
          f"  ({rate_str} ticks/sec)")
    print(f"  integrity     produced == consumed: {ok(s['produced'] == s['consumed'])}")
    print(f"  completeness  replay checkpoints == source: "
          f"{ok(s.get('rep_checkpoints', s['checkpoints']) == s['checkpoints'])} "
          f"({s.get('rep_checkpoints', s['checkpoints'])}/{s['checkpoints']})")
    # Note: the feed is pre-sorted by the producer and a FIFO preserves line order,
    # so this is a transport sanity check (did anything arrive out of seq order),
    # not a claim about reordering fidelity.
    print(f"  ordering      feed arrives in seq order over FIFO: {ok(s['seq_monotonic'])}")
    print(f"  checkpoints   book@replay == book@source: "
          f"{s['checkpoints'] - s['mismatches']}/{s['checkpoints']}")
    print(f"  final book    replay == source: {ok(s['final_ok'])}")
    verdict = (s["mismatches"] == 0 and s["final_ok"] and s["seq_monotonic"]
               and s["produced"] == s["consumed"])
    print(f"\n  RESULT: {s['consumed']:,} ticks, {s['checkpoints']} checkpoints, "
          f"{s['mismatches']} mismatches, order {'preserved' if s['seq_monotonic'] else 'BROKEN'}.")
    print("  " + ("This is the exact feed path Strategy Studio consumes "
                  "(TextTickReader / DepthUpdateByPrice) — lossless, no vendor adapter."
                  if verdict else "VALIDATION FAILED — see mismatches above."))
    return verdict


def chart_reconciliation(chart, out_png, s):
    if not chart:
        print("no checkpoints to chart"); return
    # Drop any checkpoint with a one-sided/empty book (best_bid/ask is None there),
    # which matplotlib can't plot; chart only the fully two-sided snapshots.
    chart = [c for c in chart if all(v is not None for v in c[1:5])]
    if not chart:
        print("no two-sided checkpoints to chart"); return
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t0 = chart[0][0]
    mins = [(c[0] - t0) / 6e10 for c in chart]
    src_bid = [c[1] for c in chart]
    src_ask = [c[2] for c in chart]
    rep_bid = [c[3] for c in chart]
    rep_ask = [c[4] for c in chart]

    fig, ax = plt.subplots(figsize=(11, 5.2))
    fig.suptitle("Group 13 — Strategy Studio feed replay, source vs FIFO-replayed book",
                 fontsize=13, fontweight="bold")
    # source as continuous lines
    ax.plot(mins, src_ask, color="#d73027", lw=1.1, label="source best ask", zorder=1)
    ax.plot(mins, src_bid, color="#1a9850", lw=1.1, label="source best bid", zorder=1)
    # replayed as hollow markers sitting exactly on the source lines
    ax.scatter(mins, rep_ask, facecolors="none", edgecolors="#d73027", s=22,
               linewidths=0.8, label="replayed best ask", zorder=2)
    ax.scatter(mins, rep_bid, facecolors="none", edgecolors="#1a9850", s=22,
               linewidths=0.8, label="replayed best bid", zorder=2)
    ax.set_xlabel("minutes into feed")
    ax.set_ylabel("price ($)")
    ax.set_title(f"{s['checkpoints']} checkpoints · {s['mismatches']} mismatches · "
                 f"replayed markers land exactly on the source lines", fontsize=10, loc="left")
    ax.legend(loc="best", fontsize=8, ncol=2)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(out_png, dpi=140)
    print("chart ->", out_png)


if __name__ == "__main__":
    base = os.path.expanduser("~/Documents/IEX_DATA/parsed/full")
    trd = sys.argv[1] if len(sys.argv) > 1 else f"{base}/20261103_trd.csv"
    prl = sys.argv[2] if len(sys.argv) > 2 else f"{base}/20261103_prl.csv"
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(
        HERE, "results", "ss_feed_replay_AAPL_20261103.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    stats, chart = run_demo(trd, prl)
    ok = report(stats)
    chart_reconciliation(chart, out, stats)
    sys.exit(0 if ok else 1)
