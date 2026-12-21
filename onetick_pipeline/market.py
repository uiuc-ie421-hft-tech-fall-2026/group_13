"""FIN556 unified command.

One entry point to pick a *timeline*, one or more *tickers*, a *venue*, and a
*strategy*, then load -> query OneTick -> backtest across every (day x ticker)
combination and report the combined result.

    python3 market.pyz run --timeline week:20250428 --tickers AAPL --venue NASDAQ --strategy group13
    python3 market.pyz run --timeline 20250428-20250502 --tickers AAPL,MSFT --venue IEX
    python3 market.pyz run --timeline 20250430 --tickers AAPL --venue NASDAQ --strategy-file my_strategy.py
    python3 market.pyz strategies

Design: this is a thin orchestrator over the proven per-day runner (session.py,
the same code shipped as iex-session.pyz). When invoked as
`market.pyz <YYYYMMDD> <SYMBOL> --exchange <VENUE>` it *is* that per-day runner
(falls through to session.main()); `run` loops it over the expanded timeline and
all tickers via iex_week.daily (which reuses any already-verified result), then
aggregates. Nothing new happens on the OneTick side -- the same single-day load,
verify and backtest that is already validated, just driven for many days/tickers
from one command.
"""
import argparse
import csv
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import sys
import tempfile

# --- Strategy registry -------------------------------------------------------
# A "strategy" names the engine(s) the per-day backtest runs. The per-day runner
# (session.backtest) currently runs the two-engine Group 13 set. Additional
# strategies register the result-column names they produce; wiring a brand-new
# engine class is the documented extension point (see STRATEGY_INTERFACE).
STRATEGIES = {
    'group13': {
        'label': 'Group 13 market-maker: baseline vs profit-target extension',
        'names': ('baseline', 'profit_target'),
    },
}

STRATEGY_INTERFACE = (
    "Pass --strategy-file my_strategy.py: a Python file defining "
    "STRATEGIES=[(name, EngineClass), ...] (or STRATEGY=EngineClass). Each class is "
    "built as cls(start_ns, flat_deadline_ns, end_ns, Config()), driven by "
    "replay_engine(events, engine, end) and scored by check_engine()/report() -- the "
    "easy path is to subclass the shipped engine.Engine. See example_strategy.py and "
    "STRATEGY_GUIDE.md."
)

VENUES = ('IEX', 'NASDAQ')  # full backtest path; CME is parser-probe only (session.py --exchange CME)


# --- Pure helpers (unit-tested in test_market.py, no VM needed) ---------------
def _as_date(text):
    """Parse YYYYMMDD or YYYY-MM-DD into a date."""
    compact = text.replace('-', '')
    if not re.fullmatch(r'\d{8}', compact):
        raise ValueError(f'Invalid date {text!r} (use YYYYMMDD or YYYY-MM-DD)')
    try:
        return date(int(compact[:4]), int(compact[4:6]), int(compact[6:]))
    except ValueError as exc:
        raise ValueError(f'Invalid date {text!r}: {exc}') from None


def _weekdays(first, last):
    if last < first:
        raise ValueError('Timeline end is before its start')
    out, cur = [], first
    while cur <= last:
        if cur.weekday() < 5:                      # skip Sat/Sun; holidays are a known gap
            out.append(cur.strftime('%Y%m%d'))
        cur += timedelta(days=1)
    return out


def trading_days(spec):
    """Expand a timeline spec into weekday YYYYMMDD strings.

    Accepts:  YYYYMMDD | YYYY-MM-DD           (single day, as given)
              day:YYYYMMDD                     (single day)
              week:YYYYMMDD                    (Mon-Fri of that date's week)
              month:YYYYMM                     (all weekdays in the month)
              YYYYMMDD-YYYYMMDD | ..           (inclusive weekday range)
    """
    spec = spec.strip()
    if spec.startswith('week:'):
        anchor = _as_date(spec[5:])
        monday = anchor - timedelta(days=anchor.weekday())
        return _weekdays(monday, monday + timedelta(days=4))
    if spec.startswith('month:'):
        ym = spec[6:].replace('-', '')
        if not re.fullmatch(r'\d{6}', ym):
            raise ValueError("month: expects YYYYMM")
        year, mon = int(ym[:4]), int(ym[4:])
        if not 1 <= mon <= 12:
            raise ValueError(f'Invalid month {mon}')
        first = date(year, mon, 1)
        nxt = date(year + (mon == 12), (mon % 12) + 1, 1)
        return _weekdays(first, nxt - timedelta(days=1))
    if spec.startswith('day:'):
        spec = spec[4:]
    rng = re.fullmatch(r'(\d{8})(?:\.\.|-)(\d{8})', spec)   # compact dates only -> unambiguous
    if rng:
        return _weekdays(_as_date(rng[1]), _as_date(rng[2]))
    return [_as_date(spec).strftime('%Y%m%d')]              # single day, kept even if weekend


def parse_tickers(text):
    """Comma/space separated tickers -> validated, de-duplicated, upper-cased list."""
    out = []
    for tok in re.split(r'[,\s]+', text.strip()):
        if not tok:
            continue
        sym = tok.upper()
        if not re.fullmatch(r'[A-Z0-9][A-Z0-9.-]{0,7}', sym):
            raise ValueError(f'Invalid ticker {tok!r}')
        out.append(sym)
    if not out:
        raise ValueError('No tickers given')
    return list(dict.fromkeys(out))


def _num(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def summarize(rows, strategy, names=None):
    """Aggregate per-day/ticker result rows into totals for the chosen strategy.

    `names` overrides the registry lookup (used for custom --strategy-file runs).
    """
    if names is None:
        names = STRATEGIES[strategy]['names']
    ok = [r for r in rows if r.get('status') == 'ok']
    totals = {}
    for name in names:
        vals = [_num(r.get(name + '_net_pnl')) for r in ok]
        vals = [v for v in vals if v is not None]
        totals[name] = str(sum(vals)) if vals else None
    summary = {
        'strategy': strategy,
        'requested': len(rows),
        'succeeded': len(ok),
        'failed': len(rows) - len(ok),
        'tickers': sorted({r['symbol'] for r in rows}),
        'totals_net_pnl': totals,
    }
    if 'baseline' in names and 'profit_target' in names and totals['baseline'] and totals['profit_target']:
        summary['delta_net_pnl'] = str(_num(totals['profit_target']) - _num(totals['baseline']))
    return summary


# --- Orchestration (needs the VM: session + OneTick) -------------------------
def unified(args):
    import pwd
    import iex_week                                      # stdlib-only; shells out per day

    strategy_file = getattr(args, 'strategy_file', None)
    if strategy_file:
        import session                                   # reuse the same loader the per-day runner uses
        strategy_file = Path(strategy_file).resolve()
        names = tuple(n for n, _ in session.load_strategies(strategy_file))
        strategy = re.sub(r'[^A-Za-z0-9]+', '_', strategy_file.stem) or 'custom'
        label = f'custom strategy file {strategy_file.name} ({", ".join(names)})'
    else:
        strategy = args.strategy
        if strategy not in STRATEGIES:
            sys.exit(f'Unknown strategy {strategy!r}. Available: {", ".join(STRATEGIES)}')
        names = STRATEGIES[strategy]['names']
        label = STRATEGIES[strategy]['label']
    venue = args.venue
    if venue not in VENUES:
        sys.exit(f'Venue {venue!r} not supported for backtest (use one of {", ".join(VENUES)}; '
                 f'CME is parser-probe only via the per-day runner).')
    days = trading_days(args.timeline)
    tickers = parse_tickers(args.tickers)

    root = Path(args.root) if args.root else Path('/student_work') / pwd.getpwuid(os.getuid()).pw_name
    if not root.is_dir():
        sys.exit(f'Need writable work root {root}')
    app = Path(sys.argv[0]).resolve()                   # self; routes to session.main() per day
    folder = Path(tempfile.mkdtemp(prefix=f'run-{venue}-{strategy}-', dir=root))
    print(f'Unified run | {len(tickers)} ticker(s) x {len(days)} day(s) | venue {venue} '
          f'| strategy {strategy} ({label})\nResults -> {folder}', flush=True)

    rows = []
    for ticker in tickers:
        for day in days:
            try:
                r = iex_week.daily(root, app, folder, day, ticker, venue, strategy_file, binary_load=getattr(args,'binary_load',False))
            except Exception as exc:                     # a missing capture day fails gracefully
                r = dict(exchange=venue, date=day, symbol=ticker, status='failed', error=str(exc))
                print(f'{ticker} {day} FAILED: {exc}', flush=True)
            else:
                cells = '  '.join(f'{n} {r.get(n + "_net_pnl", "?")}' for n in names)
                print(f'{ticker} {day} OK   {cells}'
                      + ('  (reused)' if r.get('reused') else ''), flush=True)
            rows.append(r)
            # Write the combined CSV incrementally so a crash still leaves partial results.
            cols = list(dict.fromkeys(k for row in rows for k in row))
            with (folder / 'combined.csv').open('w', newline='') as out:
                w = csv.DictWriter(out, cols)
                w.writeheader()
                w.writerows(rows)

    summary = dict(summarize(rows, strategy, names), venue=venue, timeline=args.timeline,
                   days=days, directory=str(folder),
                   strategy_file=str(strategy_file) if strategy_file else None)
    (folder / 'summary.json').write_text(json.dumps(summary, indent=2, default=str))
    print('\n=== Summary ===', flush=True)
    print(f"{summary['succeeded']}/{summary['requested']} runs succeeded "
          f"({summary['failed']} failed) across {len(summary['tickers'])} ticker(s).", flush=True)
    for name in names:
        total = summary['totals_net_pnl'].get(name)
        if total is not None:
            print(f"  {name:<16} net P&L {Decimal(total):+.4f} USD", flush=True)
    if 'delta_net_pnl' in summary:
        print(f"  delta (target-baseline) {Decimal(summary['delta_net_pnl']):+.4f} USD", flush=True)
    print(f'\nCombined CSV: {folder / "combined.csv"}\nSummary:      {folder / "summary.json"}', flush=True)
    return 0 if summary['failed'] == 0 and summary['succeeded'] else 1


def list_strategies():
    print('Available strategies:')
    for name, meta in STRATEGIES.items():
        print(f'  {name:<10} {meta["label"]}')
        print(f'             produces: {", ".join(meta["names"])}')
    print('\nAdd your own:', STRATEGY_INTERFACE)


def main():
    first = sys.argv[1:2]
    if first == ['strategies']:
        list_strategies()
        return
    if first == ['run']:
        p = argparse.ArgumentParser(prog='market.pyz run',
                                    description='Backtest a strategy across a timeline, tickers and a venue.')
        p.add_argument('--timeline', required=True,
                       help='YYYYMMDD | YYYY-MM-DD | day:YYYYMMDD | week:YYYYMMDD | month:YYYYMM | YYYYMMDD-YYYYMMDD')
        p.add_argument('--tickers', required=True, help='Comma/space separated, e.g. AAPL,MSFT')
        p.add_argument('--venue', type=str.upper, default='IEX', choices=VENUES)
        p.add_argument('--strategy', default='group13', choices=sorted(STRATEGIES))
        p.add_argument('--strategy-file',
                       help='Python file defining STRATEGIES=[(name,EngineClass),...] for your own '
                            'strategy (overrides --strategy; see STRATEGY_GUIDE.md / example_strategy.py)')
        p.add_argument('--binary-load', action='store_true', help='Use the OneTick C++ archive loader and bypass prior ASCII results')
        p.add_argument('--root', help='Override the /student_work/<netid> work root')
        args = p.parse_args(sys.argv[2:])
        sys.exit(unified(args))
    # Fall through: invoked as the per-day runner, e.g. `market.pyz 20250430 AAPL --exchange IEX`.
    import session
    session.main()


if __name__ == '__main__':
    main()
