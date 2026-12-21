"""FIN556 IEX or NASDAQ through OneTick and W3. CME supports parser-only samples."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import gzip
import json
import os
from pathlib import Path
import pwd
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile
from zoneinfo import ZoneInfo

import exchanges
import book
import feed
from feed import require
import vm
from reports import report

ET = ZoneInfo('America/New_York')
NS = 10**9
ROOT = Path('/student_work') / pwd.getpwuid(os.getuid()).pw_name
OT = Path('/onetick/Linux64bit/one_market_data/one_tick')
CONFIG = Path('/onetick/client_data/config/one_tick_config.txt')


def times(day):
    midnight=datetime.strptime(day,'%Y%m%d').replace(tzinfo=timezone.utc)
    start=midnight.replace(hour=10,tzinfo=ET).astimezone(timezone.utc)
    return midnight,start


def parse(work,pcap,day,symbol,env):
    src=work/'parsers/IEX/src'
    compiler=shutil.which('c++') or shutil.which('g++') or shutil.which('clang++')
    require(compiler,'Need a C++17 compiler on the VM')
    opener=gzip.open if pcap.suffix=='.gz' else open
    with opener(pcap,'rb') as stream:
        magic=stream.read(4)
    commands=[['gzip','-dc',pcap] if opener is gzip.open else ['cat',pcap]]
    if magic!=bytes.fromhex('d4c3b2a1'):
        require(shutil.which('tcpdump'),'Non-classic PCAP needs tcpdump on PATH')
        commands.append(['tcpdump','-r','-','-w','-'])
    subprocess.run([compiler,'-std=c++17','-O2','-ffp-contract=off','-pthread',
                    'iex_parser_mt.cpp','decode_messages.cpp','../../../utils/logger.cpp',
                    '-o',work/'parser'],cwd=src,env=env,check=True)
    (work/'filter.txt').write_text(symbol+'\n')
    commands.append([work/'parser','/dev/stdin',day,'filter.txt','--threads','2','--io','read'])
    jobs=[]
    with (work/'parser.log').open('w') as log:
        try:
            for cmd in commands:
                prev=jobs[-1].stdout if jobs else None
                jobs.append(subprocess.Popen(cmd,cwd=work,env=env,stdin=prev,stderr=log,
                                             stdout=log if cmd is commands[-1] else subprocess.PIPE))
                if prev:
                    prev.close()
            codes=[job.wait() for job in reversed(jobs)]
        finally:
            for job in jobs:
                if job.poll() is None:
                    job.kill()
                    job.wait()
    log=(work/'parser.log').read_text()
    require(not any(codes) and 'truncated capture' not in log,'Capture or parser failed. '+log[-1200:])


def configure(work,venue='IEX'):
    archive=work/'archive'
    archive.mkdir()
    loc=work/'locator.server'
    loc.write_text((work/'example_locator.server').read_text().replace('/vagrant/OMD/data/iex',str(archive)))
    if venue!='IEX':
        loc.write_text(loc.read_text().replace('"IEX"',f'"{venue}"'))
        generic=work/'generic'
        generic.write_text(generic.read_text().replace('IEX_LEVELS',venue+'_LEVELS'))
    cfg,n=re.subn(r'(?m)^DB_LOCATOR\.DEFAULT=.*$',f'DB_LOCATOR.DEFAULT="{loc}"',CONFIG.read_text())
    require(n==1,'Expected one DEFAULT locator')
    cfg=re.sub(r'(?m)^SERVER_LOG_DIR=.*$',f'SERVER_LOG_DIR="{work}"',cfg)
    (work/'one_tick_config.txt').write_text(cfg)
    fmt=work/'format.cfg'
    fmt.write_text(re.sub(r'(?m)^config=.*$',f'config={work}/generic',fmt.read_text()))


import struct
# Binary wire record consumed by binary_db_loader.cpp (packed, little-endian):
#   rectype(B) cap_ns send_ns msg_id raw_ns(q) price(d) size(q)
#   event_flag buy_sell_flag(i) record_type(2s) trade_id(64s) sale_flags(128s)
WIRE='<Bqqqqdqii2s64s128s'


def binary_load(work,raw,day,symbol,venue,env):
    """The prof's 'skip the ASCII' path: compile the OneTick C++ dump-writer and
    stream the in-memory parser rows straight into the archive DB as packed
    structs (no book.csv, no ascii_loader stringify). Produces the SAME three
    tick types (T, <VENUE>_LEVELS, PRL order-book state) the verify() contract
    expects, so the round-trip still matches the parser byte-for-byte."""
    compiler=shutil.which('c++') or shutil.which('g++') or shutil.which('clang++')
    require(compiler,'Need a C++ compiler on the VM for the binary loader')
    exe=work/'binary_db_loader.exe'
    subprocess.run([compiler,'-m64','-fPIC','-std=c++11','-O2','-D_REENTRANT',
                    '-D_POSIX_PTHREAD_SEMANTICS','-D__USE_XOPEN2K8',
                    f'-I{OT}/include',f'-I{OT}/gen_src/cpp_include/client_lib','-I.',
                    'binary_db_loader.cpp','-L'+str(OT/'bin'),'-lonetick','-lpthread',
                    '-ldl','-lrt','-Wl,-rpath,'+str(OT/'bin'),'-o',exe],
                   cwd=work,env=env,check=True)
    def recs():
        for r in raw['trd']:                       # trade -> type T
            yield struct.pack(WIRE,0,int(r[0]),int(r[1]),int(r[2]),int(r[3]),
                              float(r[7]),int(r[6]),0,0,b'',r[8].encode()[:63],r[9].encode()[:127])
        for r in raw['prl']:                       # price level -> type <VENUE>_LEVELS
            yield struct.pack(WIRE,1,int(r[0]),int(r[1]),int(r[2]),int(r[3]),
                              float(r[6]),int(r[7]),int(r[9]),int(r[10]),r[8].encode()[:1],b'',b'')
        for r in book.normalize(raw['prl']):       # normalized book -> type PRL (OB state)
            yield struct.pack(WIRE,2,int(r[0]),int(r[1]),int(r[2]),int(r[3]),
                              float(r[6]),int(r[7]),0,int(r[10]),r[8].encode()[:1],b'',b'')
    (work/'sorted').mkdir(exist_ok=True)
    cmd=[exe,'-date',day,'-context','DEFAULT','-dbname',venue,
                    '-archive',str(work/'archive'),'-sorted',str(work/'sorted'),
                    '-levels',venue+'_LEVELS','-symbol',symbol,'-input','-']
    # The g++-built loader needs the SYSTEM libstdc++ (GLIBCXX_3.4.21) and finds
    # libonetick via its baked-in rpath ($OT/bin). Excluding $OT/lib keeps the
    # verify path's OneTick libstdc++ (set elsewhere) from breaking the loader.
    ldenv=dict(env); ldenv['LD_LIBRARY_PATH']=str(OT/'bin')
    with subprocess.Popen(cmd,cwd=work,env=ldenv,stdin=subprocess.PIPE,bufsize=1<<20) as proc:
        try:
            with proc.stdin:
                proc.stdin.writelines(recs())
        except BrokenPipeError:
            if proc.wait():
                raise subprocess.CalledProcessError(proc.returncode,cmd)
            raise
        if proc.wait():
            raise subprocess.CalledProcessError(proc.returncode,cmd)


def verify(work,env,day,symbol,raw,venue='IEX'):
    midnight,start=times(day)
    key=venue+'::'+symbol
    def query(chain,t,seconds):
        return vm.cli_query(work,OT,env,'DEFAULT',key,chain,t.strftime('%Y%m%d%H%M%S'),
                            (t+timedelta(seconds=seconds)).strftime('%Y%m%d%H%M%S'))
    returned={}
    for kind,tick in [('trd','T'),('prl',venue+'_LEVELS')]:
        rows=vm.decode(query('PASSTHROUGH;'+tick,midnight,86400),kind,key,len(raw[kind]))
        if rows!=raw[kind]:
            a,b=next((a,b) for a,b in zip(rows,raw[kind]) if a!=b)
            raise ValueError(f'OneTick {kind} differs from parser at ID {b[2]}: {a} vs {b}')
        returned[kind]=rows
    snapshots=query('OB_SNAPSHOT_FLAT(MAX_LEVELS=1,BUCKET_INTERVAL=1,BUCKET_INTERVAL_UNITS=SECONDS);PRL',start,300)
    count=book.compare(snapshots,returned['prl'],key,int(start.timestamp()))
    return returned,count


def build_tape(rows,start):
    end=start+3600*NS
    tape=[]
    for kind,stream in rows.items():
        for row in stream:
            t=int(row[3])
            if t>end:
                continue
            if kind=='prl':
                cents=Decimal(row[6])*100
                require(cents.is_finite() and cents>0 and cents*100==int(cents*100),
                        f'Invalid level price {row[6]} at event {row[2]}')
                # Decimal keys keep distinct sub-cent levels and their deletes exact.
                price=int(cents) if cents==int(cents) else cents
                event=('PRL',int(row[10]),price,int(row[7]),row[8],int(row[9]))
            else:
                event=('T',int(Decimal(row[7])*10000),int(row[6]))
            tape.append((t,int(row[2]),*event))
    tape.sort(key=lambda r:r[:2])
    require(any(t>=start and kind=='PRL' for t,_,kind,*_ in tape),'No level activity in the W3 window')
    return tape


def load_strategies(path):
    """Load [(name, EngineClass), ...] from a user-supplied strategy file.

    The file must define STRATEGIES = [(name, EngineClass), ...] (or a single
    STRATEGY = EngineClass, named via STRATEGY_NAME or the file stem). Each class
    is constructed as cls(start_ns, flat_deadline_ns, end_ns, Config()) and must
    work with replay_engine()/check_engine()/report() -- the simplest way is to
    subclass the shipped engine.Engine. See example_strategy.py / STRATEGY_GUIDE.md.
    """
    import importlib.util
    path=Path(path).resolve()
    require(path.is_file(),f'Strategy file not found: {path}')
    spec=importlib.util.spec_from_file_location('user_strategy',path)
    module=importlib.util.module_from_spec(spec)
    sys.modules['user_strategy']=module
    spec.loader.exec_module(module)
    specs=getattr(module,'STRATEGIES',None)
    if specs is None and hasattr(module,'STRATEGY'):
        specs=[(getattr(module,'STRATEGY_NAME',path.stem),module.STRATEGY)]
    require(specs,'Strategy file must define STRATEGIES=[(name,EngineClass),...] or STRATEGY=EngineClass')
    out,seen=[],set()
    for name,cls in specs:
        require(re.fullmatch(r'[A-Za-z0-9_]{1,32}',str(name)),f'Invalid strategy name {name!r} (use [A-Za-z0-9_], <=32 chars)')
        require(name not in seen,f'Duplicate strategy name {name!r}')
        require(callable(cls),f'Strategy {name!r} is not a class/callable')
        seen.add(name)
        out.append((name,cls))
    require(out,'No strategies defined in file')
    return out


def backtest(work,rows,start,strategy_file=None):
    from config import Config
    from profit_target_extension import replay_engine, check_engine
    if strategy_file:
        specs=load_strategies(strategy_file)
    else:
        from engine import Engine
        from profit_target_extension import ProfitTargetEngine
        specs=[('baseline',Engine),('profit_target',ProfitTargetEngine)]
    end=start+3600*NS
    tape=build_tape(rows,start)
    def clock(t):
        return datetime.fromtimestamp(t//NS,ET).strftime('%H:%M:%S')+f'.{t%NS:09d}'
    results={}
    for name,cls in specs:
        engine=cls(start,end-30*NS,end,Config())
        def progress(name=name):
            total = len(tape)
            for i, event in enumerate(tape, 1):
                if i == 1 or i % 100000 == 0 or i == total:
                    print(f'{name} replay {i:,}/{total:,} events ({i/total:.0%})', flush=True)
                yield event
        replay_engine(progress(),engine,end)
        checks=check_engine(engine,getattr(engine,'cfg',None) or Config())
        results[name]={**report(work/'reports'/name,engine,clock),**checks}
        print(name,results[name],flush=True)
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('date',help='YYYYMMDD or YYYY-MM-DD')
    p.add_argument('symbol',type=str.upper)
    p.add_argument('--exchange',type=str.upper,choices=['IEX','NASDAQ','CME'],default='IEX')
    p.add_argument('--secdef',type=Path,help='CME instrument definition file')
    p.add_argument('--pcap',type=Path,help='Override the default capture file or NASDAQ directory')
    p.add_argument('--resume',type=Path,help='Verify an already loaded job without appending')
    p.add_argument('--strategy-file',type=Path,help='Python file with STRATEGIES=[(name,EngineClass),...] to backtest instead of the built-in Group 13 set')
    p.add_argument('--binary-load',action='store_true',help="Skip ASCII: load the OneTick DB with the C++ archive loader (submit_tick) instead of ascii_loader_daily")
    args=p.parse_args()
    require(__debug__,'Run without -O so accounting checks are active')
    require(re.fullmatch(r'\d{4}(-?)\d{2}\1\d{2}',args.date),'Invalid date format')
    day=args.date.replace('-','')
    midnight,start=times(day)
    symbol=args.symbol
    venue=args.exchange
    require(re.fullmatch(r'[A-Z0-9][A-Z0-9.-]{0,19}',symbol) and (venue=='CME' or len(symbol)<=8),'Invalid instrument')
    require(venue=='CME' or not args.secdef,'--secdef is CME only')
    require(not args.strategy_file or venue!='CME','--strategy-file needs IEX or NASDAQ (CME is parser-probe only)')
    pcap=(args.pcap or Path(f'/md/iex_pcaps/data_feeds_{day}_{day}_IEXTP1_DEEP1.0.pcap.gz')).resolve()
    if venue!='IEX':
        pcap=(args.pcap or exchanges.directory(day,venue)).resolve()
    if venue=='CME':
        require(not args.binary_load,'CME binary loading unsupported')
        require(not args.resume and args.pcap,'CME parser probe needs --pcap with a single capture')
        os.umask(0o077)
        work=Path(tempfile.mkdtemp(prefix='CME-'+day+'-',dir=ROOT))
        with zipfile.ZipFile(sys.argv[0]) as app:
            for item in app.namelist():
                if item.startswith('pr37/'):
                    app.extract(item,work)
        return exchanges.cme_probe(work,pcap,symbol,dict(os.environ,TMPDIR=str(work)),
                                   args.secdef.resolve() if args.secdef else None)
    if not args.resume:
        require((pcap.is_file() or (venue=='NASDAQ' and pcap.is_dir())) and os.access(pcap,os.R_OK),f'Capture unavailable: {pcap}')
    license_path=CONFIG.parent/'license.dat'
    if not os.access(license_path,os.R_OK):
        if not os.getenv('IE421_GROUP_RETRY') and 'onetick' not in subprocess.check_output(['id','-Gn'],text=True).split() and 'onetick' in subprocess.check_output(['id','-Gn',ROOT.name],text=True).split():
            os.environ['IE421_GROUP_RETRY']='1'
            os.execlp('sg','sg','onetick','-c',shlex.join([sys.executable,*sys.argv]))
        raise PermissionError(f'Cannot read {license_path}')
    for binary in (['tickdb_query.exe'] if args.binary_load or args.resume else ['ascii_loader_daily.exe','tickdb_query.exe']):
        require(os.access(OT/'bin'/binary,os.X_OK),f'Unavailable OneTick tool {binary}')
    os.umask(0o077)
    require(ROOT.is_dir() and os.access(ROOT,os.W_OK),f'Need writable {ROOT}')
    prefix=('' if venue=='IEX' else venue+'-')+f'{day}-{symbol}-'
    work=args.resume.resolve() if args.resume else Path(tempfile.mkdtemp(prefix=prefix,dir=ROOT))
    require(work.parent==ROOT and work.name.startswith(prefix) and work.is_dir(),'Wrong session folder')
    print('Session directory',work,flush=True)
    env=dict(os.environ,TMPDIR=str(work),LOG_FILE_PATH=str(work/'logfile.log'),
             ONE_TICK_CONFIG=str(work/'one_tick_config.txt'))
    nraw=None
    if not args.resume:
        with zipfile.ZipFile(sys.argv[0]) as app:
            for item in app.namelist():
                if not item.endswith('.py'):
                    app.extract(item,work)
        configure(work,venue)
        print('1/4 Parsing',pcap,symbol,flush=True)
        if venue=='NASDAQ':
            paths=exchanges.files_for_day(pcap,day)
            log=exchanges.decode(work,paths,symbol,venue,env,binary=args.binary_load)
            counts,nraw=exchanges.normalize_nasdaq(work,day,symbol,log,binary=args.binary_load)
            print('NASDAQ native rows',counts,flush=True)
        else:
            parse(work,pcap,day,symbol,env)
    env['LD_LIBRARY_PATH']=os.pathsep.join(filter(None,[str(OT/'bin'),str(OT/'lib'),env.get('LD_LIBRARY_PATH')]))
    # NASDAQ normalize returns the pinned rows in memory, so the main load path no longer
    # re-parses parser-derived CSV via feed.read (--resume and IEX/CME still do).
    raw=nraw if nraw is not None else {k:feed.read(work,k,day) for k in feed.KINDS}
    evidence=feed.session_audit(raw,day,symbol,int(midnight.timestamp()))
    marker=work/'loaded.json'
    if args.resume:
        saved=json.loads(marker.read_text())
        require(not args.binary_load or saved.get('loader')=='binary','Cannot resume ASCII as binary')
        require(saved.get('exchange','IEX')==venue and saved['source']==evidence,'Parser files changed since load')
    else:
        print('2/4 Loading',evidence['trades'],'trades and',evidence['levels'],'levels',flush=True)
        vm.check_location(work/'locator.server',venue,work/'archive',day)
        if args.binary_load:
            binary_load(work,raw,day,symbol,venue,env)
        else:
            feed.write(work/'book.csv','prl',book.normalize(raw['prl']))
            subprocess.run([OT/'bin/ascii_loader_daily.exe','-dbname',venue,'-datadate',day,
                            '-format',work/'format.cfg','-files',feed.file('trd',day),feed.file('prl',day),
                            'book.csv'],cwd=work,env=env,check=True)
        saved=dict(source=evidence,pcap=str(pcap),exchange=venue,loader='binary' if args.binary_load else 'ascii')
        if venue=='NASDAQ':
            saved.update(native=counts,parser='nasdaq_parser_mt',session_scope='03:00 through 11:00 ET capture parts inclusive')
        marker.write_text(json.dumps(saved,indent=2))
    print('For a verification retry only:',shlex.join([sys.executable,str(Path(sys.argv[0]).resolve()),day,symbol,'--exchange',venue,'--resume',str(work)]),flush=True)
    print('3/4 Checking OneTick rows and native book',flush=True)
    rows,count=verify(work,env,day,symbol,raw,venue)
    del raw
    print('4/4 Backtesting OneTick results 10:00–11:00 ET',flush=True)
    result=Path(tempfile.mkdtemp(prefix='verified-',dir=work))
    for k in rows:
        feed.write(result/(feed.file(k,day)+'.gz'),k,rows[k])
    strategies=backtest(result,rows,int(start.timestamp())*NS,args.strategy_file)
    summary=dict(**saved,native_snapshots=count,strategies=strategies,start_utc=start.isoformat(),
                 backend='OneTick DEFAULT',window_et='10:00-11:00',strategy_names=list(strategies),
                 strategy_file=str(args.strategy_file.resolve()) if args.strategy_file else None)
    (result/'SUCCESS.json').write_text(json.dumps(summary,indent=2))
    print('Verified',sum(map(len,rows.values())),'rows and',count,'book snapshots. Results',result)


if __name__=='__main__':
    main()
