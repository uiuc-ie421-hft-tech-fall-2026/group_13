"""Tests for the engine's fill model, inventory cap, and flatten."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import Engine, Resting

START, STOP, END = 1000, 9000, 10000


def fresh():
    e = Engine(trade_start_ns=START, trade_stop_ns=STOP, end_ns=END)
    # seed a book: bid 10.00x50, ask 10.02x50
    e.book.apply(0, 10.00, 50, "R")
    e.book.apply(1, 10.02, 50, "R")
    e.last_book_update_ns = START
    return e


def test_resting_bid_fills_when_trade_prints_through_it():
    e = fresh()
    e.bid = Resting(10.00, 20, START)
    e.on_trade(ts=2000, price=9.99, size=100)   # sell through our bid
    assert e.inventory == 20
    assert round(e.cash, 2) == round(-10.00 * 20, 2)
    assert any(f[1] == "BUY" for f in e.fills)


def test_resting_ask_fills_when_trade_prints_through_it():
    e = fresh()
    e.ask = Resting(10.02, 20, START)
    e.on_trade(ts=2000, price=10.03, size=100)  # buy through our ask
    assert e.inventory == -20
    assert round(e.cash, 2) == round(10.02 * 20, 2)


def test_partial_fill_limited_by_trade_size():
    # Test the fill primitive directly: on_trade intentionally requotes after a
    # fill (per spec), which would replace the partial remainder.
    e = fresh()
    e.bid = Resting(10.00, 20, START)
    e._apply_trade_fills(ts=2000, price=9.99, size=5)   # only 5 shares trade
    assert e.inventory == 5
    assert e.bid is not None and e.bid.size == 15        # 15 left resting


def test_no_fill_outside_trading_window():
    e = fresh()
    e.bid = Resting(10.00, 20, START)
    e.on_trade(ts=STOP + 100, price=9.99, size=100)  # after shutdown
    assert e.inventory == 0


def test_flatten_closes_inventory_at_mid():
    e = fresh()
    e.inventory = 30
    e.cash = -300.0
    e.flatten(ts=STOP)
    assert e.inventory == 0
    # mid is 10.01, so flatten adds 30 * 10.01 to cash
    assert round(e.cash, 2) == round(-300.0 + 30 * 10.01, 2)


def test_loss_limit_halts():
    e = fresh()
    e.cash = -26.0            # already past -25 at mid 10.01 flat
    e.inventory = 0
    e.on_trade(ts=2000, price=10.01, size=1)
    assert e.halted
    assert e.bid is None and e.ask is None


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
