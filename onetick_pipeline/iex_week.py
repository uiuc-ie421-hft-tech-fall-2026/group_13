"""Compare five weekday FIN556 runs using the existing iex-session.pyz."""
import argparse
import csv
from datetime import date, timedelta
from decimal import Decimal
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys
import tempfile

ROOT = Path('/student_work') / pwd.getpwuid(os.getuid()).pw_name
APP = Path(__file__).resolve().with_name('iex-session.pyz')
NAMES = ('baseline', 'profit_target')


def prefix(venue):
    return '' if venue=='IEX' else venue+'-'


def read_result(path, day, symbol, venue='IEX', strategy_file=None, binary_load=False):
    doc = json.loads((path/'SUCCESS.json').read_text(), parse_float=Decimal)
    if binary_load and doc.get('loader') != 'binary':
        raise ValueError('Expected verified binary load')
    src = doc['source']
    if doc.get('exchange','IEX')!=venue:
        raise ValueError('Wrong exchange')
    if (src['session'], src['symbol'], doc['backend'], doc['window_et']) != (
            day, symbol, 'OneTick DEFAULT', '10:00-11:00') or doc['native_snapshots'] < 300:
        raise ValueError('Session metadata mismatch')
    want = str(Path(strategy_file).resolve()) if strategy_file else None
    if doc.get('strategy_file') != want:                       # don't reuse a different strategy's result
        raise ValueError('Strategy mismatch')
    names = list(doc.get('strategy_names') or doc.get('strategies') or NAMES)
    row = dict(exchange=venue,date=day, symbol=symbol, status='ok', trades=src['trades'], levels=src['levels'],
               snapshots=doc['native_snapshots'], result=str(path), strategy_names='|'.join(names))
    for name in names:
        result = doc['strategies'][name]
        if result['accounting'] != 'PASS':
            raise ValueError('Accounting failed')
        for key in ('net_pnl', 'fills', 'costs', 'final_inventory'):
            row[name+'_'+key] = result[key]
        events = {}
        with (path/'reports'/name/'orders.csv').open(newline='') as stream:
            for event in csv.DictReader(stream):
                if event['event'] in ('TAKE_PROFIT', 'HALT'):
                    events.setdefault(event['event'], event['time_et'])
        row[name+'_halt_et'] = events.get('HALT','')
        if name == 'profit_target':
            row['trigger_et'] = events.get('TAKE_PROFIT','')
    if 'baseline' in names and 'profit_target' in names:        # the Group 13 pair -> keep the delta column
        row['delta'] = Decimal(row['profit_target_net_pnl']) - Decimal(row['baseline_net_pnl'])
    return row


def daily(root, app, folder, day, symbol, venue='IEX', strategy_file=None, binary_load=False):
    pattern = prefix(venue)+f'{day}-{symbol}-*/verified-*/SUCCESS.json'
    for marker in sorted(root.glob(pattern),key=lambda p:p.stat().st_mtime,reverse=True):
        try:
            return dict(read_result(marker.parent,day,symbol,venue,strategy_file,binary_load), reused=True)
        except (KeyError, ValueError, OSError, TypeError) as exc:
            print('Ignoring invalid prior result',marker,exc,flush=True)
    log = folder/(prefix(venue)+day+'.log')
    cmd = [sys.executable, str(app), day, symbol, '--exchange',venue]
    if binary_load:
        cmd.append('--binary-load')
    if strategy_file:
        cmd += ['--strategy-file', str(Path(strategy_file).resolve())]
    with log.open('w') as out:
        job = subprocess.run(cmd, cwd=folder,
                             stdout=out, stderr=subprocess.STDOUT, env=dict(os.environ,TMPDIR=str(folder)))
    text = log.read_text(errors='replace')
    if job.returncode:
        raise RuntimeError(f"{log}: "+(text.strip().splitlines()[-1][:250] if text.strip() else f'Exit {job.returncode}'))
    paths = re.findall(r'^Verified .*book snapshots\. Results (.+)$',text,re.M)
    if len(paths)!=1:
        raise ValueError('Daily runner did not report a verified result')
    return dict(read_result(Path(paths[0]),day,symbol,venue,strategy_file,binary_load), reused=False)


def run(root, app, monday, symbol, venue='IEX'):
    folder = Path(tempfile.mkdtemp(prefix=prefix(venue)+f'week-{monday}-{symbol}-', dir=root))
    print('Week report', folder, flush=True)
    rows = []
    print('Date      Baseline $   Target $    Delta $   Fills B/T   $5 trigger ET   Loss halt ET (B/T)',flush=True)
    for offset in range(5):
        day = (monday+timedelta(days=offset)).strftime('%Y%m%d')
        try:
            r = daily(root, app, folder, day, symbol, venue)
        except (RuntimeError, OSError, ValueError, KeyError, TypeError) as exc:
            r = dict(date=day, symbol=symbol, status='failed', error=str(exc))
            print(day, 'FAILED', exc, flush=True)
        else:
            fills = f"{r['baseline_fills']}/{r['profit_target_fills']}"
            halts = '/'.join(r[n+'_halt_et'][:8] or '-' for n in NAMES)
            print(f"{day} {r['baseline_net_pnl']:+11.4f} {r['profit_target_net_pnl']:+10.4f} "
                  f"{r['delta']:+10.4f} {fills:>11}   {r['trigger_et'][:8] or '-':14}  {halts}",
                  '(reused)' if r['reused'] else '',flush=True)
        rows.append(r)
        with (folder/'daily.csv').open('w', newline='') as out:
            writer = csv.DictWriter(out, list(dict.fromkeys(k for row in rows for k in row)))
            writer.writeheader()
            writer.writerows(rows)
    valid = [r for r in rows if r['status']=='ok']
    complete = len(valid)==5
    totals = {name:sum(Decimal(r[name+'_net_pnl']) for r in valid) for name in NAMES}
    delta = totals['profit_target']-totals['baseline']
    wins = sum(r['delta']>0 for r in valid)
    losses = sum(r['delta']<0 for r in valid)
    summary = dict(exchange=venue,symbol=symbol,monday=str(monday),window_et='10:00-11:00',complete=complete,
                   sessions=len(valid), target_hits=sum(bool(r['trigger_et']) for r in valid),
                   target_better=wins,target_worse=losses,tied=len(valid)-wins-losses,
                   open_inventory_days=[r['date'] for r in valid if any(r[n+'_final_inventory'] for n in NAMES)])
    if valid:
        summary.update(baseline_net=str(totals['baseline']),target_net=str(totals['profit_target']),delta=str(delta))
        print('Week' if complete else 'PARTIAL subtotal',f"({len(valid)}/5)  Baseline {totals['baseline']:+.4f} USD  "
              f"Target {totals['profit_target']:+.4f} USD  Difference {delta:+.4f} USD")
        print(f"Target triggered on {summary['target_hits']} days. Better {wins}, worse {losses}, tied {summary['tied']}.")
        if summary['open_inventory_days']:
            print('Includes marked open inventory on',summary['open_inventory_days'])
    (folder/'summary.json').write_text(json.dumps(summary,indent=2))
    print(folder/'daily.csv')
    return complete


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('date',help='Any YYYYMMDD date in the desired week')
    parser.add_argument('symbol',type=str.upper)
    args = parser.parse_args()
    day = date.fromisoformat(args.date) if '-' in args.date else date.fromisoformat(
        f'{args.date[:4]}-{args.date[4:6]}-{args.date[6:]}')
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9.-]{0,7}',args.symbol):
        parser.error('Invalid ticker')
    if not APP.is_file():
        parser.error(f'Place this file alongside {APP}')
    os.umask(0o077)
    sys.exit(0 if run(ROOT,APP,day-timedelta(days=day.weekday()),args.symbol) else 1)


def compare(root, app, day, symbol):
    """Only pair the same symbol, day, ET window and original strategy settings."""
    folder=Path(tempfile.mkdtemp(prefix=f'compare-{day}-{symbol}-',dir=root))
    print('Comparison directory',folder,flush=True)
    rows=[]
    for venue in ('IEX','NASDAQ'):
        print(venue,day,symbol,'10:00–11:00 ET',flush=True)
        result=daily(root,app,folder,day,symbol,venue)
        rows.append(result)
        print('Reused' if result['reused'] else 'Verified',result['result'],flush=True)
        for name in NAMES:
            print(f"  {name:<14} {result[name+'_net_pnl']:+.4f} USD   {result[name+'_fills']} fills   "
                  f"end inventory {result[name+'_final_inventory']}",flush=True)
    fields=['exchange','date','symbol','baseline_net_pnl','profit_target_net_pnl',
            'baseline_fills','profit_target_fills','baseline_costs','profit_target_costs',
            'baseline_final_inventory','profit_target_final_inventory','trigger_et',
            'baseline_halt_et','profit_target_halt_et','snapshots','result']
    with (folder/'comparison.csv').open('w',newline='') as out:
        writer=csv.DictWriter(out,fields,extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
    print('Saved',folder/'comparison.csv')
    return rows
