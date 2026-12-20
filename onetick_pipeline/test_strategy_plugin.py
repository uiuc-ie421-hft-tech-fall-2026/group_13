"""Unit + smoke tests for the custom --strategy-file plug-in.

Covers session.load_strategies (file contract), market.summarize with custom
names, and a local smoke test that loads example_strategy.py, replays each engine
and asserts accounting PASS -- the whole plug-in path, no VM required.

Run:  python3 -m pytest test_strategy_plugin.py -q   (or: python3 test_strategy_plugin.py)
"""
import sys
import tempfile
import textwrap
from pathlib import Path

import market
import session

HERE = Path(__file__).resolve().parent
W3 = HERE.parent / 'AAPL Tape Replay/Competition/w3'


def _write(body):
    path = Path(tempfile.mkdtemp()) / 'strat.py'
    path.write_text(textwrap.dedent(body))
    return path


def _raises(fn):
    try:
        fn()
    except Exception:
        return True
    return False


# --- session.load_strategies -------------------------------------------------
def test_load_list():
    p = _write("""
        class A: pass
        class B: pass
        STRATEGIES = [("alpha", A), ("beta", B)]
    """)
    specs = session.load_strategies(p)
    assert [n for n, _ in specs] == ["alpha", "beta"]
    assert all(callable(c) for _, c in specs)


def test_load_single_default_name():
    p = _write("""
        class MyEngine: pass
        STRATEGY = MyEngine
    """)
    assert [n for n, _ in session.load_strategies(p)] == [p.stem]


def test_load_single_explicit_name():
    p = _write("""
        class MyEngine: pass
        STRATEGY = MyEngine
        STRATEGY_NAME = "mm"
    """)
    assert [n for n, _ in session.load_strategies(p)] == ["mm"]


def test_load_missing_file():
    assert _raises(lambda: session.load_strategies(Path(tempfile.mkdtemp()) / 'nope.py'))


def test_load_no_declaration():
    assert _raises(lambda: session.load_strategies(_write("x = 1\n")))


def test_load_bad_name():
    assert _raises(lambda: session.load_strategies(_write(
        'class A: pass\nSTRATEGIES = [("bad name!", A)]\n')))


def test_load_duplicate_name():
    assert _raises(lambda: session.load_strategies(_write(
        'class A: pass\nclass B: pass\nSTRATEGIES = [("x", A), ("x", B)]\n')))


def test_load_not_callable():
    assert _raises(lambda: session.load_strategies(_write('STRATEGIES = [("x", 123)]\n')))


# --- market.summarize with custom names --------------------------------------
def test_summarize_custom_names():
    rows = [
        dict(symbol='AAPL', status='ok', wide_spread_net_pnl='1.0', target_10_net_pnl='2.0'),
        dict(symbol='AAPL', status='ok', wide_spread_net_pnl='0.5', target_10_net_pnl='-1.0'),
    ]
    s = market.summarize(rows, 'example_strategy', names=('wide_spread', 'target_10'))
    assert s['totals_net_pnl']['wide_spread'] == '1.5'
    assert s['totals_net_pnl']['target_10'] == '1.0'
    assert 'delta_net_pnl' not in s          # no baseline/profit_target pair -> no delta


# --- smoke: the shipped example actually loads, runs and balances ------------
def test_example_strategy_runs_and_balances():
    if not W3.is_dir():
        print('SKIP example smoke test (W3 engine not found at', W3, ')')
        return
    sys.path.insert(0, str(W3))
    try:
        from config import Config
        from profit_target_extension import replay_engine, check_engine
        specs = session.load_strategies(HERE / 'example_strategy.py')
        assert [n for n, _ in specs] == ['wide_spread', 'target_10']
        start, stop, end = 0, 100_000_000_000, 130_000_000_000
        for name, cls in specs:
            engine = cls(start, stop, end, Config())
            events = [                               # a two-sided book, no trades -> ends flat
                (10, 0, 'PRL', 0, 10000, 50, 'R', 0),
                (10, 1, 'PRL', 1, 10002, 50, 'R', 1),
            ]
            replay_engine(iter(events), engine, end)
            checks = check_engine(engine, engine.cfg)
            assert checks['accounting'] == 'PASS', name
            assert engine.inventory == 0, name
    finally:
        sys.path.remove(str(W3))


if __name__ == '__main__':
    import traceback
    fns = [v for k, v in sorted(globals().items()) if k.startswith('test_') and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print('PASS', fn.__name__)
        except Exception:
            failed += 1
            print('FAIL', fn.__name__)
            traceback.print_exc()
    print(f'\n{len(fns) - failed}/{len(fns)} passed')
    raise SystemExit(1 if failed else 0)
