#!/usr/bin/env python3
"""Run the IE421 AAPL replay and validate the reconstructed order book."""
from __future__ import annotations
import argparse
import csv
import hashlib
from collections import Counter
import json
import zipfile
from pathlib import Path
from decimal import Decimal
from datetime import datetime, timezone

from . import run
from .config import Config
from .engine import Engine
from .profit_target import ProfitTargetEngine, check_engine, profit_unit_checks, replay_engine


def sha256(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()

def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")

def price_ticks(value):
    scaled = Decimal(value) * 100
    if scaled != scaled.to_integral_value():
        raise ValueError("PRL price is not on a cent: " + value)
    if scaled <= 0:
        raise ValueError("PRL price is not positive: " + value)
    return int(scaled)

def audit_book(prl_path, OrderBook, out):
    counts = Counter()
    anomalies = []
    events = []
    ids = set()
    prior_key = None
    with prl_path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        needed = {"Raw Timestamp", "Message ID", "Tick Type", "Symbol", "ASK",
                  "Price", "Size", "Record Type", "Flag"}
        if not needed.issubset(reader.fieldnames or []):
            raise ValueError("PRL required columns are missing")
        for line, row in enumerate(reader, 2):
            counts["source_rows"] += 1
            try:
                if row["Symbol"].strip() != "AAPL" or row["Tick Type"].strip() != "PRL":
                    raise ValueError("Expected AAPL PRL rows only")
                ts, mid = int(row["Raw Timestamp"]), int(row["Message ID"])
                side, size, flag = int(row["ASK"]), int(row["Size"]), int(row["Flag"])
                record = row["Record Type"].strip()
                px = price_ticks(row["Price"])
                if side not in (0, 1) or flag not in (0, 1):
                    raise ValueError("Invalid ASK or Flag")
                if record not in ("R", "Z") or (record == "R" and size <= 0) or (record == "Z" and size != 0):
                    raise ValueError("Invalid record type / size")
                key = (ts, mid)
                if prior_key is not None and key < prior_key:
                    counts["source_order_inversions"] += 1
                prior_key = key
                if mid in ids:
                    raise ValueError("Duplicate PRL Message ID")
                ids.add(mid)
                events.append((ts, mid, line, side, px, size, record, flag))
            except (ValueError, KeyError, ArithmeticError) as error:
                counts["invalid_rows"] += 1
                anomalies.append({"line": line, "kind": "INVALID_ROW", "detail": str(error)})
    if not events:
        raise ValueError("No valid AAPL PRL events")
    events.sort(key=lambda item: item[:2])
    actual = OrderBook()
    reference = {0: {}, 1: {}}
    pending = False
    for ts, mid, line, side, px, size, record, flag in events:
        counts["applied_rows"] += 1
        counts["flag_" + str(flag) + "_rows"] += 1
        if record == "R":
            reference[side][px] = size
        else:
            if px not in reference[side]:
                counts["deletes_of_absent_levels"] += 1
                anomalies.append({"line": line, "kind": "DELETE_ABSENT", "detail": str((side, px))})
            reference[side].pop(px, None)
        actual.apply(side, px, size, record)
        # Compare every complete side map after every source operation.
        if actual.bids != reference[0] or actual.asks != reference[1]:
            counts["source_to_book_mismatches"] += 1
            anomalies.append({"line": line, "kind": "LEVEL_MISMATCH", "detail": "Current OrderBook differs from independent PRL state"})
        pending = flag == 0
        if pending:
            continue
        counts["complete_updates"] += 1
        expected_bid = max(reference[0], default=None)
        expected_ask = min(reference[1], default=None)
        if (actual.best_bid(), actual.best_ask()) != (expected_bid, expected_ask):
            counts["bbo_mismatches"] += 1
            anomalies.append({"line": line, "kind": "BBO_MISMATCH", "detail": str((expected_bid, expected_ask))})
        bid, ask = actual.best_bid(), actual.best_ask()
        if bid is not None and ask is not None:
            counts["two_sided_complete_updates"] += 1
            if bid == ask:
                counts["locked_complete_updates"] += 1
                anomalies.append({"line": line, "kind": "LOCKED", "detail": str(bid)})
            elif bid > ask:
                counts["crossed_complete_updates"] += 1
                anomalies.append({"line": line, "kind": "CROSSED", "detail": str((bid, ask))})
        for side_flag in (False, True):
            n = len(reference[int(side_flag)])
            expected_depth = sum(reference[int(side_flag)].values())
            if n and actual.depth(n, is_ask=side_flag) != expected_depth:
                counts["depth_mismatches"] += 1
                anomalies.append({"line": line, "kind": "DEPTH_MISMATCH", "detail": str(side_flag)})
    counts["unfinished_batches"] = int(pending)
    if pending:
        anomalies.append({"line": events[-1][2], "kind": "UNFINISHED_BATCH", "detail": "Final flag is 0"})
    required_zero = ("invalid_rows", "deletes_of_absent_levels", "source_to_book_mismatches",
                     "bbo_mismatches", "depth_mismatches", "locked_complete_updates",
                     "crossed_complete_updates", "unfinished_batches")
    for name in required_zero:
        counts.setdefault(name, 0)
    expected = {"source_rows": 75546, "flag_0_rows": 16029, "complete_updates": 59517}
    coverage_ok = all(counts[k] == value for k, value in expected.items())
    result = {
        "expected_counts": expected,
        "coverage_ok": coverage_ok,
        "status": "PASS" if coverage_ok and all(counts[name] == 0 for name in required_zero) else "FAIL",
        "input": prl_path.name,
        "scope": "All supplied AAPL PRL rows; same OrderBook class used by the replay engine",
        "replay_order": ["Raw Timestamp", "Message ID"],
        "crossing_checks": "Only after Flag=1",
        "level_checks": "Full current bid/ask maps compared to independent PRL state after each row",
        "external_reference_book_used": False,
        "counts": dict(counts),
    }
    write_json(out / "order_book_checks.json", result)
    checks = dict(expected, applied_rows=counts["source_rows"],
                  flag_1_rows=expected["complete_updates"])
    checks.update({key: 0 for key in required_zero})
    with (out / "order_book_validation_summary.csv").open("w", newline="", encoding="utf-8") as fp:
        writer = csv.writer(fp)
        writer.writerow(["check", "observed", "expected", "status"])
        for key, target in checks.items():
            observed = counts.get(key, 0)
            writer.writerow([key, observed, target, "PASS" if observed == target else "FAIL"])
        writer.writerow(["two_sided_complete_updates", counts["two_sided_complete_updates"], "", "INFO"])
        writer.writerow(["overall", "", "", result["status"]])
    with (out / "order_book_anomalies.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["line", "kind", "detail"])
        writer.writeheader()
        writer.writerows(anomalies)
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trades", type=Path, required=True)
    parser.add_argument("--book", type=Path, required=True)
    parser.add_argument("--target", type=Decimal, default=Decimal("5"))
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "results" / "new_replay")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O so account and unit checks are enabled")
    for file in (args.trades, args.book):
        if not file.is_file():
            parser.error("Missing input: " + str(file))
    out = args.out.resolve()
    archive = out.with_name(out.name + ".zip")
    if out.exists() or archive.exists():
        parser.error("Choose a fresh --out path to preserve previous results")
    out.mkdir(parents=True)
    cfg = Config()
    unit_status = profit_unit_checks()
    events = run.load_events(str(args.trades), str(args.book))
    if not events:
        raise RuntimeError("No replay events")
    baseline = replay_engine(events, Engine(run.TRADE_START, run.TRADE_STOP, run.END, cfg), run.END)
    candidate = replay_engine(events, ProfitTargetEngine(run.TRADE_START, run.TRADE_STOP, run.END, cfg,
                                                        args.target), run.END)
    # Same-day restart checks are sensitivity checks, not independent test days.
    late = replay_engine(events, ProfitTargetEngine(run.TRADE_START + 1800 * 10**9,
                                                    run.TRADE_STOP, run.END, cfg, args.target), run.END)
    unfavorable = replay_engine(events, ProfitTargetEngine(run.TRADE_START + 1200 * 10**9,
                                                          run.TRADE_STOP, run.END, cfg, args.target), run.END)
    engines = {"baseline": baseline, "profit_target": candidate,
               "restart_10_30": late, "restart_10_20": unfavorable}
    all_results = {}
    for name, engine in engines.items():
        checks = check_engine(engine, cfg)
        result = run.summarize(engine)
        stop = getattr(engine, "profit_stop", None)
        result["profit_stop"] = ({**stop, "time_et": run.et_str(stop["ts"])} if stop else None)
        result["accounting_checks"] = checks
        all_results[name] = result
        destination = out / name
        run.write_outputs(engine, result, str(destination))
        try:
            run.chart(engine, str(destination / "backtest_AAPL_20261103.png"), result)
        except ImportError:
            pass
    evidence = {"generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "method": "Native Python replay using the shared replay modules plus ProfitTargetEngine",
                "target_dollars": str(args.target), "merged_events": len(events),
                "config": __import__("dataclasses").asdict(cfg),
                "profit_unit_checks": unit_status, "results": all_results}
    audit = audit_book(args.book, type(baseline.book), out)
    counts = audit["counts"]
    replay_counts = Counter(e[2] for e in events)
    replay_ok = (
        replay_counts == {"PRL": 32198, "T": 18386}
        and baseline.finished and bool(baseline.fills)
        and baseline.inventory == 0 and not baseline.orders
        and baseline.strategy.state == "SHUTDOWN"
        and cfg.inventory_limit == 100
        and not any(r[1] == "SUBMIT" and r[3] == "QUOTE" and r[0] >= run.TRADE_STOP
                    for r in baseline.log)
    )
    status = "PASS" if replay_ok and audit["status"] == "PASS" else "REVIEW"
    evidence["w3d_status"] = status
    evidence["replay_checks_passed"] = replay_ok
    evidence["replay_rows"] = dict(replay_counts)
    evidence["order_book_status"] = audit["status"]
    evidence["input_sha256"] = {path.name: sha256(path) for path in (args.trades, args.book)}
    write_json(out / "comparison.json", evidence)
    a, b = all_results["baseline"], all_results["profit_target"]
    report = (
        "# W3 profit-target research comparison\n\n"
        "Both strategies use the same AAPL replay window and execution rules.\n\n"
        "| Metric | Baseline | Profit target |\n| --- | ---: | ---: |\n"
        f"| Gross P&L | {a['gross_pnl']} | {b['gross_pnl']} |\n"
        f"| Net P&L | {a['net_pnl']} | {b['net_pnl']} |\n"
        f"| Costs | {a['costs']} | {b['costs']} |\n"
        f"| Fills | {a['fills']} | {b['fills']} |\n"
        f"| Max absolute inventory | {a['max_abs_inventory']} | {b['max_abs_inventory']} |\n"
        f"| Final inventory | {a['final_inventory']} | {b['final_inventory']} |\n\n"
        "The profit trigger estimates liquidation at the current opposite best price, "
        "subtracts costs already paid and expected closing costs, and triggers at the chosen target. "
        "It cancels normal quotes, sends FLATTEN through the unchanged model, and stops new quoting "
        "for the session. It does not book estimated P&L as realized cash. Final P&L uses actual simulated fills.\n\n"
        f"Profit-exit unit checks: {unit_status}.\n\n"
        f"10:30 restart net P&L: {all_results['restart_10_30']['net_pnl']}. "
        f"10:20 restart net P&L: {all_results['restart_10_20']['net_pnl']}.\n\n"
        "The original fee, loss-limit, cap, ordering and execution rules are retained. "
        "These are same-day, model-dependent results. This is not evidence of reliable profitability "
        "on other days. Queue position and order-entry latency are not modeled.\n"
    )
    (out / "PnL_Comparison.md").write_text(report, encoding="utf-8")
    lines = [
        "# AAPL backtest and order-book validation", "",
        f"**checks: {status}**", "",
        "## Baseline replay", "",
        "The lightweight backtester processes the November 3, 2026 IEX AAPL window from "
        "10:00 to 11:00 ET, including earlier events for book construction. The Week 1 strategy "
        "uses five-level imbalance and inventory skew when quoting, caps inventory at ±100 shares, "
        "and cancels quotes and requests flattening on a confirmed loss breach or scheduled shutdown at 10:59:30 ET.",
        "", "| Metric | Python run |", "| --- | ---: |",
        f"| PRL updates / trade prints fed through session end | {replay_counts['PRL']:,} / {replay_counts['T']:,} |",
        f"| Reached session end | {baseline.finished} |",
        f"| Quote fills / flatten fills | {a['quote_fills']} / {a['flatten_fills']} |",
        f"| Gross P&L / costs / net P&L (USD) | {a['gross_pnl']:.3f} / {a['costs']:.3f} / {a['net_pnl']:.3f} |",
        f"| Maximum absolute / final inventory (shares) | {a['max_abs_inventory']} / {a['final_inventory']} |",
        f"| Open orders at session end | {len(baseline.orders)} |",
        f"| Last flatten fill (ET) | {a['flatten_done_et']} |", "",
        "## Order-book checks", "",
        "The audit processes the entire PRL file with the same OrderBook class used by the baseline. "
        "It compares both price-to-size maps after every replacement or deletion. For each completed "
        "update (flag 1), it checks the best prices and depth against an independent reconstruction. "
        "A two-sided book is locked when best bid equals best ask and crossed when best bid exceeds best ask. "
        "Flag 0 leaves the update open, so those intermediate states are excluded from the crossing count.",
        "", "| Check | Count |", "| --- | ---: |",
    ]
    for label, key in [
        ("PRL rows", "source_rows"), ("Partial rows (flag 0)", "flag_0_rows"),
        ("Completed updates (flag 1)", "complete_updates"),
        ("Two-sided completed updates", "two_sided_complete_updates"),
        ("Locked completed books", "locked_complete_updates"),
        ("Crossed completed books", "crossed_complete_updates"),
        ("Rows with price-level mismatches", "source_to_book_mismatches"),
        ("Best-price mismatches", "bbo_mismatches"), ("Depth mismatches", "depth_mismatches"),
        ("Invalid rows", "invalid_rows"), ("Deletes of absent levels", "deletes_of_absent_levels"),
        ("Unfinished batches at file end", "unfinished_batches"),
    ]:
        lines.append(f"| {label} | {counts.get(key, 0):,} |")
    lines.extend([
        "", "## Files and reproduction", "",
        "The baseline directory contains fills.csv, orders.csv, inventory_pnl.csv and summary.json. "
        "See [validation summary](order_book_validation_summary.csv) for check counts and [audit details](order_book_checks.json) for scope. A header-only anomaly log means no exceptions were found. order_book_anomalies.csv identifies "
        "affected source rows. comparison.json records input hashes, configuration and replay counts. "
        "The optional profit-target experiment and same-day restarts are reported in PnL_Comparison.md.",
        "", "Run with Python 3.10 or later and the original trade and PRL CSVs. Choose a new output path.", "",
        "```bash", "python -m backtester.replay.validate --trades data/20261103_trd.csv --book data/20261103_prl.csv --out replay_new",
        "```", "",
    ])
    (out / "README.md").write_text("\n".join(lines), encoding="utf-8")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as handle:
        for file in out.rglob("*"):
            if file.is_file():
                handle.write(file, file.relative_to(out))
    print("\n".join(lines))
    print("Generated package:", archive)
    return 0 if status == "PASS" else 1

if __name__ == "__main__":
    raise SystemExit(main())
