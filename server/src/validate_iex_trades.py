"""Compare an ET window of November 3 IEX AAPL trades with the parsed CSV."""

import argparse
import csv
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import NamedTuple

from iex_query_examples import LOAD_DATE, SYMBOL, run_query


CSV_CLOCKS = {
    "capture": "Packet Capture Time",
    "send": "Send Time",
    "event": "Raw Timestamp",
}


class Trade(NamedTuple):
    time_ns: int
    trade_id: str
    size: int
    price: float


def read_reference(path, clock, start_ns, end_ns):
    time_column = CSV_CLOCKS[clock]
    _, ticker = SYMBOL.split("::")
    trades = []
    with path.open(newline="") as source:
        for row in csv.DictReader(source):
            if row["Tick Type"] != "T" or row["Symbol"] != ticker:
                continue
            time_ns = int(row[time_column])
            if start_ns <= time_ns < end_ns:
                trades.append(Trade(time_ns, row["Trade ID"], int(row["Size"]), float(row["Price"])))
    return trades


def read_onetick(otq, start_utc, end_utc):
    from pandas import Timestamp, notna

    _lib = otq.OneTickLib(None)
    query = otq.Graph(otq.Passthrough().tick_type("T"))
    frame = run_query(otq, query, start_utc, end_utc)
    if frame.empty:
        return []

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


def compare_trades(reference, actual):
    return sum((Counter(reference) & Counter(actual)).values())


def write_plot(reference, actual, start, end, summary, path, *, actual_label="OneTick T"):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from pandas import to_datetime

    fig, ax = plt.subplots(figsize=(10, 5), layout="constrained")
    for trades, label, style in (
        (reference, "Parsed CSV", {"s": 12, "color": "#1764ab"}),
        (actual, actual_label, {"s": 28, "facecolors": "none", "edgecolors": "#d35b25"}),
    ):
        times = to_datetime([trade.time_ns for trade in trades], unit="ns", utc=True)
        ax.scatter(times, [trade.price for trade in trades], label=label, **style)
    ax.set_title(f"{SYMBOL} trades | {start:%Y-%m-%d}\n{summary}")
    ax.set(xlim=(start, end), xlabel="Eastern time", ylabel="Trade price (USD)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S", tz=start.tzinfo))
    ax.grid(alpha=0.25)
    ax.legend()
    try:
        fig.savefig(path, dpi=150)
    finally:
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="Parsed 20261103_trd.csv or corresponding AAPL slice")
    parser.add_argument("--start", default="10:00", help="Start of the window in ET (HH:MM)")
    parser.add_argument("--end", default="10:15", help="Exclusive end of the window in ET (HH:MM)")
    parser.add_argument("--clock", choices=CSV_CLOCKS, default="capture", help="CSV time column (default capture)")
    parser.add_argument("--output", type=Path, default=Path("iex_aapl_trade_validation.png"), help="Output PNG path")
    args = parser.parse_args()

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

    try:
        import onetick.query as otq
    except ImportError as error:
        parser.exit(2, f"OneTick client unavailable ({error}). Run in a configured OneTick environment.\n")

    start_utc, end_utc = (bound.astimezone(timezone("UTC")) for bound in (start, end))
    reference = read_reference(args.csv, args.clock, Timestamp(start_utc).value, Timestamp(end_utc).value)
    actual = read_onetick(otq, start_utc.replace(tzinfo=None), end_utc.replace(tzinfo=None))
    matched = compare_trades(reference, actual)
    if not reference and not actual:
        status = "INCONCLUSIVE (both sources empty)"
    elif matched == len(reference) == len(actual):
        status = "MATCH"
    else:
        status = "MISMATCH"

    summary = (f"{status} | {matched:,} matched | {len(reference) - matched:,} CSV only | "
               f"{len(actual) - matched:,} OneTick only | CSV {args.clock} clock")
    write_plot(reference, actual, start, end, summary, args.output)
    print(summary)
    print(f"Plot saved to {args.output}")
    return 0 if status == "MATCH" else 1


if __name__ == "__main__":
    raise SystemExit(main())
