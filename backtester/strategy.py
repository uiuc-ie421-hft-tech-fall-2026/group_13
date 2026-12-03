"""Inventory-aware market-making strategy.

Implements Xinning's Week 1 spec (merged PR #10): fair value from mid plus a
5-level order-book imbalance signal minus an inventory skew, passive-clamped
one-cent quotes, and a hard +/-100 inventory cap enforced with same-side
working quantity.

Pure/stateless w.r.t. market data: given a book snapshot and current inventory
+ working orders, it returns the desired (bid_price, bid_size, ask_price,
ask_size). The engine owns order state, fills, timing and risk halts.
"""
from __future__ import annotations
import math
from dataclasses import dataclass

TICK = 0.01
HALF_SPREAD = 0.01          # quote +/- 1 cent around fair value
IMBALANCE_DEPTH = 5         # price levels per side
MAX_IMBALANCE_SHIFT = 0.01  # signal can move fair value at most +/- 1 cent
MAX_INVENTORY_SHIFT = 0.02  # inventory can move fair value at most +/- 2 cents
INVENTORY_LIMIT = 100       # hard cap, shares
BASE_SIZE = 20              # shares per side
MAX_VENUE_SPREAD = 0.05     # pull quotes if IEX spread wider than this


def _floor_cent(x: float) -> float:
    return math.floor(x * 100 + 1e-9) / 100.0


def _ceil_cent(x: float) -> float:
    return math.ceil(x * 100 - 1e-9) / 100.0


@dataclass
class Quote:
    bid_price: float | None
    bid_size: int
    ask_price: float | None
    ask_size: int


def imbalance(bid_depth: int, ask_depth: int) -> float:
    total = bid_depth + ask_depth
    if total == 0:
        return 0.0
    return max(-1.0, min(1.0, (bid_depth - ask_depth) / total))


def fair_value(mid: float, imb: float, inventory: int) -> float:
    signal_shift = MAX_IMBALANCE_SHIFT * imb
    inventory_shift = MAX_INVENTORY_SHIFT * (inventory / INVENTORY_LIMIT)
    return mid + signal_shift - inventory_shift


def desired_quote(book, inventory: int, working_buy: int, working_ask: int) -> Quote:
    """Return the desired two-sided quote, or None sides when we shouldn't quote."""
    best_bid, best_ask = book.best_bid(), book.best_ask()
    mid, spread = book.mid(), book.spread()
    if mid is None or spread is None or book.is_crossed():
        return Quote(None, 0, None, 0)
    if spread > MAX_VENUE_SPREAD:
        return Quote(None, 0, None, 0)

    bid_depth = book.depth(IMBALANCE_DEPTH, is_ask=False)
    ask_depth = book.depth(IMBALANCE_DEPTH, is_ask=True)
    if bid_depth + ask_depth == 0:
        return Quote(None, 0, None, 0)

    fv = fair_value(mid, imbalance(bid_depth, ask_depth), inventory)

    # Passive-clamped prices: never cross the touch.
    raw_bid = _floor_cent(fv - HALF_SPREAD)
    raw_ask = _ceil_cent(fv + HALF_SPREAD)
    bid_price = min(raw_bid, best_bid)
    ask_price = max(raw_ask, best_ask)

    # Hard-cap sizes using worst-case same-side working quantity.
    buy_capacity = INVENTORY_LIMIT - inventory - working_buy
    sell_capacity = INVENTORY_LIMIT + inventory - working_ask
    bid_size = min(BASE_SIZE, max(0, buy_capacity))
    ask_size = min(BASE_SIZE, max(0, sell_capacity))

    if bid_size == 0:
        bid_price = None
    if ask_size == 0:
        ask_price = None
    # Never let a (clamped) bid and ask cross or lock.
    if bid_price is not None and ask_price is not None and bid_price >= ask_price:
        return Quote(None, 0, None, 0)
    return Quote(bid_price, bid_size, ask_price, ask_size)
