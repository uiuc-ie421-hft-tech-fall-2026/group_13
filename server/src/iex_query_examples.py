"""Run one read-only example against the full November 3, 2026 IEX load."""

import argparse
from datetime import datetime


SYMBOL = "IEX::AAPL"
LOAD_DATE = datetime(2026, 11, 3)
RAW_QUERIES = {
    "trades": ("T", 37_651),
    "price-levels": ("PRL", 75_546),
}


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
    return pd.DataFrame(result.output(SYMBOL).data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", choices=(*RAW_QUERIES, "vwap"))
    args = parser.parse_args()

    import onetick.query as otq

    _lib = otq.OneTickLib(None)  # Keep the OneTick client alive for the query.

    if args.example == "vwap":
        start = LOAD_DATE.replace(hour=15, minute=1)
        end = LOAD_DATE.replace(hour=15, minute=3)
        expected_rows = 2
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
    else:
        start = LOAD_DATE
        end = datetime(2026, 11, 4)
        tick_type, expected_rows = RAW_QUERIES[args.example]
        query = otq.Graph(otq.Passthrough().tick_type(tick_type))

    frame = run_query(otq, query, start, end)
    row_count = len(frame)
    print(f"{args.example} {SYMBOL}: {row_count:,} rows")
    if frame.empty:
        parser.exit(1, "No rows returned. Check the IEX database and load date.\n")

    print(frame.head(3).to_string(index=False))
    if row_count != expected_rows:
        parser.exit(1, f"Expected {expected_rows:,} rows for this query window.\n")


if __name__ == "__main__":
    main()
