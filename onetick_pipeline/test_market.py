"""Unit tests for the unified command's pure logic (no VM required).

Run:  python3 -m pytest test_market.py -q      (or: python3 test_market.py)
"""
import market


# --- trading_days ------------------------------------------------------------
def test_single_compact_day():
    assert market.trading_days('20250430') == ['20250430']


def test_single_dashed_day():
    assert market.trading_days('2025-04-30') == ['20250430']


def test_day_prefix():
    assert market.trading_days('day:20250430') == ['20250430']


def test_week_spec_is_monday_to_friday():
    # 2025-04-30 is a Wednesday; its week is Mon 04-28 .. Fri 05-02.
    assert market.trading_days('week:20250430') == [
        '20250428', '20250429', '20250430', '20250501', '20250502']


def test_week_spec_from_the_monday_itself():
    assert market.trading_days('week:20250428')[0] == '20250428'


def test_month_spec_skips_weekends_and_covers_the_month():
    days = market.trading_days('month:202504')
    assert days[0] == '20250401'            # Tue
    assert days[-1] == '20250430'           # Wed
    assert '20250405' not in days           # Sat
    assert '20250406' not in days           # Sun
    assert all(len(d) == 8 for d in days)
    assert len(days) == 22                  # weekdays in April 2025


def test_range_compact():
    assert market.trading_days('20250428-20250502') == [
        '20250428', '20250429', '20250430', '20250501', '20250502']


def test_range_dotdot():
    assert market.trading_days('20250428..20250502')[0] == '20250428'


def test_range_excludes_weekends():
    # Fri 05-02 through Mon 05-05 -> only Fri and Mon.
    assert market.trading_days('20250502-20250505') == ['20250502', '20250505']


def test_bad_date_raises():
    for bad in ('2025043', 'abcde', '20251301', 'week:nope', 'month:2025'):
        try:
            market.trading_days(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f'{bad!r} should have raised')


def test_backwards_range_raises():
    try:
        market.trading_days('20250502-20250428')
    except ValueError:
        pass
    else:
        raise AssertionError('backwards range should raise')


# --- parse_tickers -----------------------------------------------------------
def test_tickers_comma_and_case():
    assert market.parse_tickers('aapl,MSFT') == ['AAPL', 'MSFT']


def test_tickers_spaces_and_dedupe():
    assert market.parse_tickers('AAPL  MSFT, AAPL') == ['AAPL', 'MSFT']


def test_tickers_reject_bad():
    for bad in ('', ',', 'TOOLONGSY', 'aa pl!'):
        try:
            market.parse_tickers(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f'{bad!r} should have raised')


def test_tickers_allow_dot_dash():
    assert market.parse_tickers('BRK.B,ES-1') == ['BRK.B', 'ES-1']


# --- strategy registry -------------------------------------------------------
def test_group13_registered():
    assert 'group13' in market.STRATEGIES
    assert market.STRATEGIES['group13']['names'] == ('baseline', 'profit_target')


# --- summarize ---------------------------------------------------------------
def test_summarize_totals_and_delta():
    rows = [
        dict(symbol='AAPL', status='ok', baseline_net_pnl='1.5', profit_target_net_pnl='2.0'),
        dict(symbol='AAPL', status='ok', baseline_net_pnl='-0.5', profit_target_net_pnl='0.5'),
        dict(symbol='MSFT', status='failed', error='no capture'),
    ]
    s = market.summarize(rows, 'group13')
    assert s['requested'] == 3 and s['succeeded'] == 2 and s['failed'] == 1
    assert s['totals_net_pnl']['baseline'] == '1.0'
    assert s['totals_net_pnl']['profit_target'] == '2.5'
    assert s['delta_net_pnl'] == '1.5'
    assert s['tickers'] == ['AAPL', 'MSFT']


def test_summarize_all_failed():
    rows = [dict(symbol='AAPL', status='failed', error='x')]
    s = market.summarize(rows, 'group13')
    assert s['succeeded'] == 0 and s['totals_net_pnl']['baseline'] is None
    assert 'delta_net_pnl' not in s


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
