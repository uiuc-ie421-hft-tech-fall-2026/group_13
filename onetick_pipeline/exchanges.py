"""FIN556 feed-A capture selection and PR 37 parser adapters."""
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from zoneinfo import ZoneInfo

import feed
from feed import require

ET=ZoneInfo('America/New_York')
NS=10**9

# Fixed little-endian POD rows emitted by nasdaq_parser_mt.cpp --binary (no CSV stringify).
# Field order mirrors native_*.csv so the shared normalize transform below is byte-identical.
_PRL_BIN=struct.Struct('<qqQQQIcccc8s')   # cap send msg_id raw shares price type rec_type flag ask symbol
_TRD_BIN=struct.Struct('<qqQQQQIc8s40s')  # cap send msg_id raw match shares price type symbol sale_cond


def _native_rows(work,kind,binary):
    """Yield one native row (list of str columns, HEAD[kind]+[extra] order) per parser record,
    from native_{kind}.csv (text) or native_{kind}.bin (--binary). The binary branch rebuilds
    the exact column strings the CSV writer would have produced, so normalize is unchanged."""
    if not binary:
        extra='Side' if kind=='trd' else 'Num Orders'
        with (work/f'native_{kind}.csv').open(newline='') as stream:
            reader=csv.reader(stream)
            require(next(reader)==feed.HEAD[kind]+[extra],'Unexpected ITCH columns')
            for row in reader:
                yield row
        return
    data=(work/f'native_{kind}.bin').read_bytes()
    spec=_TRD_BIN if kind=='trd' else _PRL_BIN
    require(len(data)%spec.size==0,f'Truncated native_{kind}.bin')
    if kind=='trd':
        for cap,send,msg,rawts,match,shares,price,code,sym,cond in spec.iter_unpack(data):
            yield [str(cap),str(send),str(msg),str(rawts),code.decode(),sym.rstrip(b'\0').decode(),
                   str(shares),f'{price//10000}.{price%10000:04d}',str(match),cond.rstrip(b'\0').decode(),'']
    else:
        for cap,send,msg,rawts,shares,price,code,rt,flag,ask,sym in spec.iter_unpack(data):
            yield [str(cap),str(send),str(msg),str(rawts),code.decode(),sym.rstrip(b'\0').decode(),
                   f'{price//10000}.{price%10000:04d}',str(shares),rt.decode(),flag.decode(),ask.decode(),'0']


def directory(day, exchange):
    return Path('/db_pcaps') / {'NASDAQ':'xnas_pcaps','CME':'glbx_pcaps'}[exchange] / day


def files_for_day(folder, day):
    """Previous-day evening files share the same UTC folder. Never mix sessions."""
    local=datetime.strptime(day,'%Y%m%d').replace(tzinfo=ET)
    start=local.replace(hour=3).astimezone(timezone.utc)
    if folder.is_file():
        return [folder]
    paths=[]
    for minute in range(0,481,10):
        stamp=(start+timedelta(minutes=minute)).strftime('%Y%m%dT%H%M%S')
        stem=folder/f'ny4-xnas-tvitch-a-{stamp}.pcap'
        hit=next((p for p in (Path(str(stem)+'.zst'),stem) if p.is_file()),None)
        # Quiet pre-market intervals sometimes have no file. The decoder also
        # checks Mold sequence continuity across the supplied parts.
        require(hit or (minute and minute<390),f'Missing NASDAQ capture {stem}.zst')
        if hit:
            paths.append(hit)
    return paths


def decode(work, paths, symbol, venue, env, secdef=None, binary=False):
    require(paths and all(p.is_file() for p in paths),'Missing capture file')
    compiler=shutil.which('c++') or shutil.which('g++') or shutil.which('clang++')
    require(compiler,'Need a C++17 compiler')
    src=work/'pr37'/('NASDAQ_ITCH' if venue=='NASDAQ' else 'CME')/'src'
    cmd=[compiler,'-std=c++17','-O2','-pthread',src/(venue.lower()+'_parser_mt.cpp'),'-o',work/'parser']
    if any(p.suffix=='.zst' for p in paths):
        if sys.platform=='darwin' and Path('/opt/homebrew/include/zstd.h').exists():
            cmd.extend(['-I/opt/homebrew/include','-L/opt/homebrew/lib'])
        cmd.extend(['-DMT_HAVE_ZSTD=1','-lzstd'])
    else:
        cmd.append('-DMT_HAVE_ZSTD=0')
    subprocess.run(cmd,cwd=work,env=env,check=True)
    (work/'captures.txt').write_text(''.join(str(p.resolve())+'\n' for p in paths))
    (work/'filter.txt').write_text(symbol+'\n')
    cmd=[work/'parser','@captures.txt','native','filter.txt','--threads','2','--zstd-threads','2']
    if binary:
        cmd.append('--binary')   # emit native_*.bin (fixed POD rows), no CSV stringify
    if secdef:
        cmd.extend(['--secdef',secdef])
    print(f'{venue} | {len(paths)} capture(s) | {paths[0].name} through {paths[-1].name}',flush=True)
    log=work/'parser.log'
    with log.open('w') as out:
        job=subprocess.run(cmd,cwd=work,env=env,stdout=out,stderr=subprocess.STDOUT)
    text=log.read_text(errors='replace')
    require(job.returncode==0 and 'truncated capture' not in text, f'Parser failed: {text[-1000:]}')
    labels=(['missing messages','session changes','bad packets on the feed','unknown order refs',
             'over-executions','duplicate refs','short messages','no-directory messages',
             'broken trades (not written)'] if venue=='NASDAQ' else
            ['missing packets:', 'out-of-order/duplicate packets:'])
    for label in labels:
        m=re.search(re.escape(label)+r'\s+(\d+)',text)
        require(m and int(m[1])==0,f'Check {label} in {log} before using this capture')
    return text


def normalize_nasdaq(work,day,symbol,log,binary=False):
    """Validate + canonicalize parser output into the pinned session rows. Reads native_*.csv,
    or native_*.bin when binary (the prof's no-stringify path: the parser emits packed POD rows
    and nothing re-parses CSV between the parser and the DB load). Writes the pinned {day}_*.csv
    (the ascii_loader / --resume artifact) and returns (counts, raw) so the caller skips feed.read."""
    local=datetime.strptime(day,'%Y%m%d').replace(tzinfo=ET)
    midnight=int(local.timestamp())*NS
    counts={}
    raw={}
    for kind in ('trd','prl'):
        prior=0
        count=excluded=0
        last_exchange=0
        out=[]
        for row in _native_rows(work,kind,binary):
            count+=1
            cap,send,seq,rawts=map(int,row[:4])
            require(row[5]==symbol and send==midnight+rawts and 0<=rawts<86400*NS,
                    f'Wrong ITCH session or symbol at {seq}')
            last_exchange=max(last_exchange,rawts)
            code=row[4]
            # A single execution first trades, then updates its level.
            # A replace writes old then new. Retain wire IDs in native_*.csv.
            if kind=='trd':
                require(code in ('E','C','P','Q'),'Unexpected ITCH trade')
                if 'NON_PRINTABLE' in row[9]:
                    excluded+=1
                    continue
                slot=0
            else:
                require(code in 'AFECXDU' and row[9] in ('0','1'),'Unexpected ITCH level')
                slot=int(row[9])
            event=2*seq+slot
            require(prior<event<2**63,'Repeated/out-of-order ITCH sequence')
            prior=event
            row[2:5]=[str(event),str(send),feed.KINDS[kind][0]]
            col=7 if kind=='trd' else 6
            row[col]=format(Decimal(row[col]),'.6f')
            out.append(row[:-1])
        feed.write(work/feed.file(kind,day),kind,out)
        raw[kind]=out
        counts[kind]=count
        if kind=='prl':
            require(last_exchange>=11*3600*NS,'Need ITCH level coverage through 11:00 ET')
        else:
            counts['non_printable_excluded']=excluded
    match=re.search(r'rows: trd (\d+) prl (\d+)',log)
    require(match and tuple(map(int,match.groups()))==(counts['trd'],counts['prl']),
            'ITCH row counts do not match parser.log')
    return counts, raw


def cme_probe(work,path,symbol,env,secdef):
    require(symbol.isdigit() or secdef,'CME needs a numeric SecurityID or --secdef for symbol lookup')
    require(path.is_file(),'Choose one CME .pcap.zst with --pcap')
    decode(work,[path],symbol,'CME',env,secdef)
    counts={}
    for kind in ('trd','prl'):
        with (work/f'native_{kind}.csv').open(newline='') as stream:
            rows=csv.DictReader(stream)
            counts[kind]=sum(1 for _ in rows)
    require(sum(counts.values()),'No matching CME rows in this capture')
    print('CME parser only. Native trade and depth files in',work,counts)
