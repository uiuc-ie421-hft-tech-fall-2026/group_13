"""IE421 Group 13 | fixed AAPL session, 2026-11-03."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from handoff import exchange, receive
from vm import bundle
from install import paths, publish
from feed import DAY, KINDS, HEAD, audit, file, get, require, write

HERE = Path(__file__).resolve().parent
HOME = HERE.parent
CLIP_ORIGIN = 55399870  # full capture message ID offset, see clip() below
START = 1793718000 * 10**9

def parse(repo, pcap, work):
    src = repo/'server/parsers/IEX/src'
    subprocess.run(['c++','-std=c++17','-O2','-ffp-contract=off',src/'iex_parser.cpp',
                    src/'decode_messages.cpp',repo/'server/utils/logger.cpp','-o','parser'],
                   cwd=work,check=True)
    (work/'symbols').write_text('AAPL\n')
    # Convert PCAPNG to classic microsecond PCAP without another 44 GB file.
    with subprocess.Popen(['tcpdump','-r',pcap,'-w','-'],stdout=subprocess.PIPE) as stream:
        try:
            subprocess.run(['./parser','/dev/stdin',DAY,'symbols'],cwd=work,
                           stdin=stream.stdout,check=True)
        finally:
            stream.stdout.close()
        require(stream.wait()==0,'tcpdump failed')
    return get(work)

def clip(rows,k):
    # The decoder lesson uses packet-slice IDs. Keep full IDs for the hour and backtest.
    lo, hi = {'trd':(43435,8606466),'prl':(49727,8622809)}[k]
    result=[]
    for row in rows:
        local = int(row[2])-CLIP_ORIGIN
        if lo<=local<=hi:
            result.append([*row[:2],str(local),*row[3:]])
    require(len(result)=={'prl':865,'trd':576}[k], 'Parser clip boundaries changed')
    return result

def local(feed, out):
    # Store the full parser schema, including exchange timestamps and sale conditions.
    con = sqlite3.connect(out/'events.sqlite')
    with con:
        for kind,rows in feed.items():
            fields = ','.join('"'+name+'" TEXT NOT NULL' for name in HEAD[kind])
            con.execute(f'CREATE TABLE {kind} ({fields}, PRIMARY KEY ("Message ID"))')
            con.executemany(f'INSERT INTO {kind} VALUES ('+','.join('?'*len(rows[0]))+')',rows)
    actual = {k:[list(r) for r in con.execute(f'SELECT * FROM {k} ORDER BY CAST("Message ID" AS INTEGER)')] for k in KINDS}
    con.close()
    return actual

def build(repo, unreal, out, actual, info):
    loaders = repo/'server/dataloaders'
    sys.path.insert(0,str(loaders))
    import query_back
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        staged_repo = stage/'repo'
        feed = staged_repo/'server/dataloaders/example_data/iex_20261103'
        feed.mkdir(parents=True)
        for path in ('server/parsers','server/utils','backtester','server/dataloaders/onetick_lite.py'):
            (staged_repo/path).symlink_to(repo/path)
        for k,rows in actual.items():
            write(feed/file(k),k,rows)
            write(feed/(file(k)+'.gz'),k,rows)
            write(feed/f'aapl_1000_1005_{k}.csv',k,clip(rows,k))
        # Independent SQL reconstruction vs the parser-side book, even on a remote export.
        checked,mm = query_back.validate_lite('AAPL',str(feed/file('prl')),str(feed/file('trd')),
                                             START,START+300*10**9)
        require(checked==301 and not mm,f'Local SQL snapshots {checked}, mismatches {len(mm)}')
        info['local_reconstruction'] = dict(checked=checked,mismatches=0,window='10:00-10:05 ET capture')
        tape = stage/'Content/Tape'
        tape.mkdir(parents=True)
        for f in unreal.glob('*.py'):
            shutil.copyfile(f,stage/f.name)
        shutil.copytree(unreal/'Competition',stage/'Competition',ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copyfile(HERE/'reports.py',stage/'reports.py')
        env = dict(os.environ,IE421_FEED=str(feed),PYTHONDONTWRITEBYTECODE='1')
        env.pop('PYTHONOPTIMIZE',None)
        def run(*argv):
            print('Running',argv[0],flush=True)
            subprocess.run([sys.executable,'-B',*argv],env=env,cwd=stage,check=True)
        run(repo/'tools/csv_to_text_tick.py',feed/file('trd'),feed/file('prl'),out/'AAPL.txt.gz')
        deck = tape/'AAPL_IEX_20261103.json'
        run('export_aapl_tape.py',staged_repo,deck)
        run('export_stations.py',staged_repo,deck)
        for name in ['export_decoder','export_canyon_trace','check_decoder','reports']:
            run(name+'.py')
        run('export_strategy.py','reports')
        for name in ['Competition/build','export_market','export_orders','check_market','check_orders']:
            run(name+'.py')
        info['backtests'] = {p.parent.name:json.loads(p.read_text()) for p in (stage/'reports').glob('*/summary.json')}
        info['different_from_installed'] = []
        for path in tape.rglob('*.json'):
            rel = path.relative_to(tape)
            installed = unreal/'Content/Tape'/rel
            if not installed.exists() or json.loads(path.read_text())!=json.loads(installed.read_text()):
                info['different_from_installed'].append(str(rel))
        (stage/'reports').rename(out/'reports')
        tape.rename(out/'Tape')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--install',action='store_true',help='Update changed TapeDeck JSON after validation')
    p.add_argument('--repo',type=Path,default=Path.home()/'Documents/group_02_project-fork')
    p.add_argument('--unreal',type=Path,default=HOME/'AAPL Tape Replay')
    p.add_argument('--output',type=Path,default=HOME/'output')
    inp=p.add_mutually_exclusive_group()
    inp.add_argument('--pcap',type=Path)
    inp.add_argument('--csv',type=Path)
    remote=p.add_mutually_exclusive_group()
    remote.add_argument('--ssh',help='Approved FIN556 SSH alias, defaults to verify only')
    p.add_argument('--db',default='IEX')
    p.add_argument('--load-empty-archive',help='Only with --ssh. Explicitly load the dedicated empty VM directory')
    remote.add_argument('--return-zip',type=Path,help='Import VM query results and compare to selected input')
    args=p.parse_args()
    if args.ssh is not None and not args.ssh.strip():
        p.error('SSH alias is empty')
    if args.load_empty_archive is not None and not args.load_empty_archive.strip():
        p.error('Archive path is empty')
    if args.load_empty_archive and not args.ssh:
        p.error('--load-empty-archive requires --ssh')
    repo=args.repo.resolve()
    loaders=repo/'server/dataloaders'
    args.output.mkdir(parents=True,exist_ok=True)
    out=Path(tempfile.mkdtemp(prefix='iex-',dir=args.output.resolve()))
    print('Run directory',out,flush=True)
    source=args.pcap or args.csv or loaders/'example_data/iex_20261103'
    raw=parse(repo,source.resolve(),out) if args.pcap else get(source)
    info=audit(raw)
    require(info==audit(get(loaders/'example_data/iex_20261103')), 'Source differs from committed AAPL day')
    print(info,flush=True)
    info['input']=str(source)
    if not args.return_zip:
        bundle(raw,loaders,out/'fin556.pyz')
    if args.ssh:
        args.return_zip=exchange(args.ssh,out,args.db,args.load_empty_archive)
    if args.return_zip:
        actual,info['remote']=receive(args.return_zip,info)
        if args.ssh:
            require(info['remote'].get('context')=='DEFAULT' and
                    info['remote'].get('symbol_query')==args.db+'::AAPL','Wrong FIN556 archive')
        info['backend']='Imported OneTick CLI export'
    else:
        actual=local(raw,out)
        info['backend']='Local SQLite'
    require(actual==raw,'Queried events differ from source')
    info['matched_events']=sum(map(len,actual.values()))
    build(repo,args.unreal.resolve(),out,actual,info)
    require({p.relative_to(out/'Tape') for p in (out/'Tape').rglob('*.json')}==paths(),
            'Unexpected generated file set')
    if args.install:
        info['installed']=publish(out,args.unreal.resolve()/'Content/Tape')
    (out/'SUCCESS.json').write_text(json.dumps(info,indent=2)+'\n')
    print('PASS',info['backend'],out,flush=True)

if __name__=='__main__':
    main()
