"""Run one read-only example against the full November 3, 2026 IEX load."""

import argparse
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path


TICKER = "AAPL"
SYMBOL = f"IEX::{TICKER}"
LOAD_DATE = datetime(2026, 11, 3)
DAY_END = LOAD_DATE + timedelta(days=1)
MINUTE = timedelta(minutes=1)
VWAP_START = LOAD_DATE.replace(hour=15, minute=1)
VWAP_END = VWAP_START + 2 * MINUTE
TICK_TYPES = {"trades": "T", "price-levels": "PRL"}
EXPECTED_ROWS = {"trades": 37_651, "price-levels": 75_546, "vwap": 2}


def run_query(otq, query, start, end):
    """Run an AAPL query with an initialized client and UTC query bounds."""
    import pandas as pd

    result = otq.run(
        query,
        symbols=SYMBOL,
        start=start,
        end=end,
        timezone="UTC",
        time_as_nsec=True,
    )
    output = result.output(SYMBOL)
    error = getattr(output, "error", None)
    if error:
        raise RuntimeError(f"OneTick query failed for {SYMBOL} ({error}).")

    frame = pd.DataFrame(output.data)
    # The native API exposes the primary tick time as Time in NumPy output.
    if "TIMESTAMP" not in frame:
        frame = frame.rename(columns={"Time": "TIMESTAMP"})
    return frame


def run_onetick_example(otq, example):
    _lib = otq.OneTickLib(None)  # Keep the OneTick client alive for the query.

    if example == "vwap":
        query = otq.Graph(otq.Chainlet(
            otq.Passthrough(fields="PRICE, SIZE").tick_type("T"),
            otq.WhereClause(where="PRICE > 0 and SIZE > 0"),
            otq.ComputeEp(
                "VWAP, SUM(INPUT_FIELD_NAME=SIZE) VOLUME, NUM_TICKS NUM_TRADES",
                bucket_interval=60,
                bucket_interval_units="SECONDS",
                append_output_field_name=False,
            ),
            otq.WhereClause(where="NUM_TRADES > 0"),
        ))
        return run_query(otq, query, VWAP_START, VWAP_END)

    query = otq.Graph(otq.Passthrough().tick_type(TICK_TYPES[example]))
    return run_query(otq, query, LOAD_DATE, DAY_END)


def run_lite_example(lite, database, example):
    from pandas import DataFrame, Timestamp

    # OneTick-lite includes the end bound. Convert the exclusive ends to ns.
    if example in TICK_TYPES:
        query = {"trades": lite.query_trades, "price-levels": lite.query_prl}[example]
        return DataFrame(query(database, TICKER, Timestamp(LOAD_DATE).value, Timestamp(DAY_END).value - 1))

    rows = []
    minute = VWAP_START
    while minute < VWAP_END:
        next_minute = minute + MINUTE
        start_ns = Timestamp(minute).value
        result = lite.query_vwap(database, TICKER, start_ns, Timestamp(next_minute).value - 1)
        if result["trades"]:
            rows.append({
                "MINUTE_START_UTC": Timestamp(minute, tz="UTC"),
                "VWAP": result["vwap"],
                "VOLUME": result["volume"],
                "NUM_TRADES": result["trades"],
            })
        minute = next_minute
    return DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=f"{__doc__} Native OneTick is the default backend.")
    parser.add_argument("example", choices=EXPECTED_ROWS)
    parser.add_argument("--lite-db", type=Path, metavar="SQLITE_DB",
                        help="Use an existing OneTick-lite SQLite database in read-only mode")
    args = parser.parse_args()

    if args.lite_db is None:
        try:
            import onetick.query as otq
        except ImportError as error:
            parser.exit(2, f"OneTick client unavailable ({error}). Use a configured client or --lite-db.\n")
        backend = "OneTick"
        frame = run_onetick_example(otq, args.example)
    else:
        try:
            import onetick_lite as lite
        except ImportError as error:
            parser.exit(2, f"OneTick-lite unavailable ({error}). Add server/dataloaders to PYTHONPATH.\n")
        backend = "OneTick-lite"
        try:
            with closing(lite.connect_read_only(args.lite_db)) as database:
                frame = run_lite_example(lite, database, args.example)
        except sqlite3.Error as error:
            parser.exit(2, f"Could not query {args.lite_db} ({error}). Check the OneTick-lite load.\n")

    expected_rows = EXPECTED_ROWS[args.example]
    row_count = len(frame)
    print(f"{args.example} {SYMBOL}: {row_count:,} rows ({backend})")
    if frame.empty:
        parser.exit(1, "No rows returned. Check the IEX database and load date.\n")

    print(frame.head(3).to_string(index=False, float_format="{:.6f}".format))
    if row_count != expected_rows:
        parser.exit(1, f"Expected {expected_rows:,} rows for this query window.\n")


if __name__ == "__main__":
    main()
