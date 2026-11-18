"""Unit tests for the order book and strategy math."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from order_book import OrderBook
from strategy import (imbalance, fair_value, desired_quote,
                      BASE_SIZE, INVENTORY_LIMIT)


def book_with(bids, asks):
    b = OrderBook()
    for p, s in bids:
        b.apply(is_ask=0, price=p, size=s, record_type="R")
    for p, s in asks:
        b.apply(is_ask=1, price=p, size=s, record_type="R")
    return b


# ---- order book ----
def test_best_bid_ask_and_mid():
    b = book_with([(10.00, 5), (9.99, 8)], [(10.02, 4), (10.03, 7)])
    assert b.best_bid() == 10.00
    assert b.best_ask() == 10.02
    assert b.mid() == 10.01
    assert round(b.spread(), 2) == 0.02
    assert not b.is_crossed()


def test_remove_level_with_Z():
    b = book_with([(10.00, 5)], [(10.02, 4)])
    b.apply(is_ask=0, price=10.00, size=0, record_type="Z")
    assert b.best_bid() is None


def test_depth_sums_nearest_levels():
    b = book_with([(10.00, 5), (9.99, 8), (9.98, 100)],
                  [(10.02, 4), (10.03, 7)])
    assert b.depth(2, is_ask=False) == 13      # 5 + 8, not the far 100
    assert b.depth(5, is_ask=True) == 11       # 4 + 7


def test_crossed_detection():
    b = book_with([(10.05, 5)], [(10.00, 4)])
    assert b.is_crossed()


# ---- strategy math ----
def test_imbalance_bounds_and_sign():
    assert imbalance(100, 0) == 1.0
    assert imbalance(0, 100) == -1.0
    assert imbalance(50, 50) == 0.0
    assert imbalance(0, 0) == 0.0


def test_fair_value_inventory_skew():
    # long inventory lowers fair value, short raises it
    assert fair_value(10.00, 0.0, +100) == 10.00 - 0.02
    assert fair_value(10.00, 0.0, -100) == 10.00 + 0.02
    assert fair_value(10.00, 0.0, 0) == 10.00


def test_quotes_never_cross_the_touch():
    b = book_with([(10.00, 50)], [(10.02, 50)])
    q = desired_quote(b, inventory=0, working_buy=0, working_ask=0)
    assert q.bid_price <= 10.00          # passive: at or below best bid
    assert q.ask_price >= 10.02          # passive: at or above best ask
    assert q.bid_price < q.ask_price


def test_hard_cap_blocks_further_buys_when_long():
    b = book_with([(10.00, 50)], [(10.02, 50)])
    q = desired_quote(b, inventory=+100, working_buy=0, working_ask=0)
    assert q.bid_size == 0 and q.bid_price is None   # cannot buy more
    assert q.ask_size == BASE_SIZE                   # can still sell


def test_cap_accounts_for_working_quantity():
    b = book_with([(10.00, 50)], [(10.02, 50)])
    q = desired_quote(b, inventory=+90, working_buy=0, working_ask=0)
    assert q.bid_size == 10              # 100 - 90 = only 10 more allowed


def test_wide_spread_pulls_quotes():
    b = book_with([(10.00, 50)], [(10.20, 50)])   # 20c spread > 5c cutoff
    q = desired_quote(b, inventory=0, working_buy=0, working_ask=0)
    assert q.bid_price is None and q.ask_price is None


if __name__ == "__main__":
    import traceback
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = 0
    for fn in fns:
        try:
            fn(); passed += 1; print(f"PASS {fn.__name__}")
        except Exception:
            print(f"FAIL {fn.__name__}"); traceback.print_exc()
    print(f"\n{passed}/{len(fns)} passed")
    sys.exit(0 if passed == len(fns) else 1)
