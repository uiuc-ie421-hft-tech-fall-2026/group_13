"""Compare an ET window of November 3 IEX AAPL trades with the parsed CSV."""

import argparse
import csv
import gzip
import json
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime
from math import fsum
from pathlib import Path
from statistics import median
from typing import NamedTuple, Optional

from iex_query_examples import LOAD_DATE, SYMBOL, TICKER, run_query


CSV_CLOCKS = {
    "capture": "Packet Capture Time",
    "send": "Send Time",
    "event": "Raw Timestamp",
}


class Trade(NamedTuple):
    time_ns: int
    trade_id: Optional[str]
    size: int
    price: float


def read_reference(path, clock, start_ns, end_ns, *, include_trade_id=True):
    time_column = CSV_CLOCKS[clock]
    trades = []
    open_csv = gzip.open if path.suffix == ".gz" else open
    with open_csv(path, "rt", newline="") as source:
        for row in csv.DictReader(source):
            if row["Tick Type"] != "T" or row["Symbol"] != TICKER:
                continue
            time_ns = int(row[time_column])
            if start_ns <= time_ns < end_ns:
                trade_id = row["Trade ID"] if include_trade_id else None
                trades.append(Trade(time_ns, trade_id, int(row["Size"]), float(row["Price"])))
    return trades


def read_onetick(otq, start_utc, end_utc):
    from pandas import Timestamp, notna

    _lib = otq.OneTickLib(None)
    query = otq.Graph(otq.Passthrough().tick_type("T"))
    frame = run_query(otq, query, start_utc, end_utc)
    if frame.empty:
        return []

    missing_fields = {"TIMESTAMP", "TRADE_ID", "SIZE", "PRICE"}.difference(frame.columns)
    if missing_fields:
        raise ValueError(f"OneTick T output is missing fields ({', '.join(sorted(missing_fields))}).")

    primary_times = frame["TIMESTAMP"].map(Timestamp)
    if primary_times.isna().any():
        raise ValueError("OneTick returned a trade without a primary TIMESTAMP.")
    primary_ns = [timestamp.value for timestamp in primary_times]
    for column in ("COLLECTION_TIME", "SEND_TIME"):
        if column in frame:
            offsets_ns = [
                time_ns - field_time.value
                for time_ns, field_time in zip(primary_ns, frame[column].map(Timestamp))
                if notna(field_time)
            ]
            if offsets_ns:
                offset = median(offsets_ns) / 1_000_000_000
                print(f"Median OneTick TIMESTAMP minus {column} = {offset:+.6f} s")
            else:
                print(f"Median OneTick TIMESTAMP minus {column} = unavailable (no valid timestamps)")

    trades = []
    for time_ns, trade_id, size, price in zip(primary_ns, frame["TRADE_ID"], frame["SIZE"], frame["PRICE"]):
        if isinstance(trade_id, bytes):
            trade_id = trade_id.decode("ascii")
        trades.append(Trade(time_ns, str(trade_id), int(size), float(price)))
    return trades


def read_onetick_lite(lite, database, start_ns, end_ns):
    # OneTick-lite's upper bound is inclusive.
    rows = lite.query_trades(database, TICKER, start_ns, end_ns - 1)
    return [Trade(row["TIMESTAMP"], None, row["SIZE"], row["PRICE"]) for row in rows]


def compare_trades(reference, actual):
    return sum((Counter(reference) & Counter(actual)).values())


def trade_totals(trades):
    volume = sum(trade.size for trade in trades)
    vwap = round(fsum(trade.price * trade.size for trade in trades) / volume, 6) if volume else None
    return {"trades": len(trades), "volume_shares": volume, "vwap_usd": vwap}


def write_plot(reference, actual, start, end, match_summary, path, *, clock, actual_label):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from matplotlib.ticker import StrMethodFormatter
    from pandas import to_datetime

    fig, ax = plt.subplots(figsize=(7.2, 4.4), facecolor="white")
    fig.subplots_adjust(left=0.13, right=0.95, bottom=0.15, top=0.70)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#DDE4EB", linewidth=0.7)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("bottom", "left"):
        ax.spines[side].set_color("#8493A3")
    ax.tick_params(axis="both", labelsize=9, colors="#344659")

    for trades, label, style in (
        (reference, "Parsed trade CSV", {"s": 9, "color": "#174A7E", "linewidths": 0, "zorder": 3}),
        (actual, actual_label, {"s": 23, "facecolors": "none", "edgecolors": "#B95116", "linewidths": 0.65}),
    ):
        times = to_datetime([trade.time_ns for trade in trades], unit="ns", utc=True)
        ax.scatter(times, [trade.price for trade in trades], label=label, **style)

    offset = start.strftime("%z")
    zone = f"{start.tzname()}, UTC{offset[:3]}:{offset[3:]}"
    ax.set(xlim=(start, end), xlabel=f"Time of day ({zone})", ylabel="Trade price (USD per share)")
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(tz=start.tzinfo, minticks=4, maxticks=6))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S", tz=start.tzinfo))
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:.2f}"))
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.01), borderaxespad=0, ncol=2, frameon=False, fontsize=9)

    date = f"{start:%B} {start.day}, {start:%Y}"
    clock_label = "Packet capture" if clock == "capture" else f"IEX {clock}"
    ax.text(0, 1.34, f"IEX {TICKER} trade validation", transform=ax.transAxes,
            fontsize=16, fontweight="bold", color="#172A3C")
    ax.text(0, 1.23, f"{date}  ·  {clock_label} clock", transform=ax.transAxes,
            fontsize=10, color="#344659")
    ax.text(0, 1.12, match_summary, transform=ax.transAxes, fontsize=10, color="#172A3C")
    try:
        fig.savefig(path, dpi=300)
    finally:
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=f"{__doc__} Native OneTick is the default backend.")
    parser.add_argument("csv", type=Path, help="Parsed 20261103 trades (.csv or .csv.gz)")
    parser.add_argument("--start", default="10:00", help="Start of the window in ET (HH:MM)")
    parser.add_argument("--end", default="10:15", help="Exclusive end of the window in ET (HH:MM)")
    parser.add_argument("--clock", choices=CSV_CLOCKS, default="capture", help="CSV time column (default capture)")
    lite_options = parser.add_mutually_exclusive_group()
    lite_options.add_argument("--lite-db", type=Path, metavar="SQLITE_DB",
                              help="Use an existing OneTick-lite SQLite database in read-only mode")
    lite_options.add_argument("--lite-prl", type=Path, metavar="PRL_CSV",
                              help="Load both CSVs into an in-memory OneTick-lite database")
    parser.add_argument("--output", type=Path, default=Path("iex_aapl_trade_validation.png"), help="Output PNG path")
    parser.add_argument("--results", type=Path, help="Save the validation counts and totals as JSON")
    args = parser.parse_args()

    lite_mode = args.lite_db is not None or args.lite_prl is not None
    if lite_mode and args.clock != "capture":
        parser.error("OneTick-lite uses the capture clock. Use --clock capture.")

    inputs = {path.resolve() for path in (args.csv, args.lite_db, args.lite_prl) if path is not None}
    outputs = [path.resolve() for path in (args.output, args.results) if path is not None]
    if inputs.intersection(outputs) or len(outputs) != len(set(outputs)):
        parser.error("Use distinct files for the inputs, plot, and results.")

    from pandas import Timestamp
    from pytz import timezone

    eastern = timezone("America/New_York")
    try:
        start = eastern.localize(datetime.combine(LOAD_DATE, datetime.strptime(args.start, "%H:%M").time()))
        end = eastern.localize(datetime.combine(LOAD_DATE, datetime.strptime(args.end, "%H:%M").time()))
    except ValueError:
        parser.error("Use HH:MM for --start and --end.")
    if start >= end:
        parser.error("--end must be later than --start.")

    start_utc, end_utc = (bound.astimezone(timezone("UTC")) for bound in (start, end))
    start_ns, end_ns = Timestamp(start_utc).value, Timestamp(end_utc).value
    reference = read_reference(args.csv, args.clock, start_ns, end_ns, include_trade_id=not lite_mode)
    if lite_mode:
        backend = "OneTick-lite"
        try:
            import onetick_lite as lite
        except ImportError as error:
            parser.exit(2, f"OneTick-lite unavailable ({error}). Add server/dataloaders to PYTHONPATH.\n")
        try:
            connection = (lite.connect_read_only(args.lite_db) if args.lite_db is not None
                          else lite.load_day(str(args.csv), str(args.lite_prl)))
            with closing(connection) as database:
                actual = read_onetick_lite(lite, database, start_ns, end_ns)
        except sqlite3.Error as error:
            parser.exit(2, f"Could not query OneTick-lite ({error}). Check the database load.\n")
    else:
        backend = "OneTick"
        try:
            import onetick.query as otq
        except ImportError as error:
            parser.exit(2, f"OneTick client unavailable ({error}). Run in a configured OneTick environment.\n")
        actual = read_onetick(otq, start_utc.replace(tzinfo=None), end_utc.replace(tzinfo=None))

    matched = compare_trades(reference, actual)
    if not reference and not actual:
        status = "INCONCLUSIVE (both sources empty)"
    elif matched == len(reference) == len(actual):
        status = "MATCH"
    else:
        status = "MISMATCH"

    csv_only = len(reference) - matched
    database_only = len(actual) - matched
    summary = (f"{status} | {matched:,} matched | {csv_only:,} CSV only | "
               f"{database_only:,} {backend} only | CSV {args.clock} clock")
    match_summary = (f"{matched:,} trades matched  ·  {csv_only + database_only:,} unmatched"
                     if reference or actual else "Inconclusive  ·  Both sources returned zero trades")
    write_plot(reference, actual, start, end, match_summary, args.output,
               clock=args.clock, actual_label=f"{backend} read-back")
    print(summary)
    print(f"Plot saved to {args.output}")
    if args.results is not None:
        fields = ["TIMESTAMP", "SIZE", "PRICE"] if lite_mode else ["TIMESTAMP", "TRADE_ID", "SIZE", "PRICE"]
        report = {
            "status": status,
            "backend": backend,
            "symbol": SYMBOL,
            "tick_type": "T",
            "clock": args.clock,
            "window": {
                "start_et": start.isoformat(),
                "end_et_exclusive": end.isoformat(),
                "start_ns": start_ns,
                "end_ns_exclusive": end_ns,
            },
            "match_fields": fields,
            "reference_csv": str(args.csv),
            "database_file": args.lite_db.name if args.lite_db is not None else None,
            "csv": trade_totals(reference),
            "database": trade_totals(actual),
            "matched": matched,
            "csv_only": csv_only,
            "database_only": database_only,
            "plot_file": args.output.name,
        }
        args.results.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"Results saved to {args.results}")
    return 0 if status == "MATCH" else 1


if __name__ == "__main__":
    raise SystemExit(main())
