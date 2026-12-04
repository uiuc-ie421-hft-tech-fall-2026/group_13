"""Producer side of the Strategy Studio integration seam.

Turns parsed IEX CSVs into an ordered Strategy Studio text-tick feed. Today the
source is our parsed CSVs; when OneTick access lands, only this producer changes
(query OneTick -> text-tick) and the consumer/validation stay identical.
"""
from __future__ import annotations
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from csv_to_text_tick import iter_trades, iter_prl  # noqa: E402


def feed_lines(trd_csv: str, prl_csv: str):
    """Yield text-tick lines in feed order (by IEX Message ID), trades + book merged."""
    rows = list(iter_trades(trd_csv)) + list(iter_prl(prl_csv))
    rows.sort(key=lambda x: x[0])              # by Message ID = feed sequence
    for _seq, line in rows:
        yield line
