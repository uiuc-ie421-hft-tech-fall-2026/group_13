"""FIN556 handoff. Run python3 fin556.pyz check, load or verify."""
import argparse
import csv
import datetime
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile
from book import SCHEMA, normalize, compare
from feed import DAY, KINDS, audit, file, get, require, write

HERE = Path(__file__).resolve().parent
EXTRA = """field CAP_NS long = ( get 0 )
field SEND_NS long = ( get 1 )
field RAW_NS long = ( get 3 )
"""

def schema(loaders):
    generic=(loaders/'generic').read_text()
    require(generic.count('field COLLECTION_TIME')==2 and 'type T =' in generic,'Review changed loader schema')
    generic=generic.replace('field COLLECTION_TIME',EXTRA+'field COLLECTION_TIME')
    generic=generic.replace('field TRADE_ID','field SALE_FLAGS string[128] = ( get 9 )\nfield TRADE_ID')
    generic=generic.replace('type PRL =','type IEX_LEVELS =') + SCHEMA
    require('type IEX_LEVELS =' in generic,'Review PRL field map')
    return generic

def bundle(raw, loaders, path):
    generic=schema(loaders)
    with zipfile.ZipFile(path,'x',zipfile.ZIP_DEFLATED) as z, tempfile.TemporaryDirectory() as folder:
        z.write(HERE/'vm.py','__main__.py')
        z.write(HERE/'book.py','book.py')
        z.write(HERE/'feed.py','feed.py')
        z.write(loaders/'format.cfg','format.cfg')
        z.writestr('generic',generic)
        z.writestr('reference.json',json.dumps(audit(raw)))
        for k in KINDS:
            tmp=Path(folder)/file(k)
            write(tmp,k,raw[k])
            z.write(tmp,tmp.name)

def decode(text,kind,symbol,count=None):
    """Read the CLI's repeating descriptors. Keep decimal prices and integer nanoseconds."""
    header=None
    rows=[]
    for row in csv.reader(io.StringIO(text)):
        if not row:
            continue
        if row[0].startswith('DATA_QUALITY_CHANGE'):
            require('MISSING' not in row,'Missing data reported by OneTick')
            continue
        if row[0]=='TIMESTAMP':
            header=row
            continue
        require(header and len(row)==len(header) and row[-2:]==[symbol,'events'],
                'Unexpected tickdb_query output: '+str(row[:3]))
        r=dict(zip(header,row))
        cap=int(r['CAP_NS'])
        stamp=r['TIMESTAMP']
        sec,ns=divmod(cap,10**9)
        utc=datetime.datetime.fromtimestamp(sec,datetime.timezone.utc).strftime('%Y%m%d%H%M%S')
        expected=f'{utc}.{ns:09d}'
        valid=(stamp in (str(cap//10**6),str(cap),expected,expected[:18]))
        require(valid, f"{kind} message {r['MESSAGE_ID']}: TIMESTAMP={stamp!r}, CAP_NS={cap}, expected UTC {expected}")
        base=[str(cap),r['SEND_NS'],r['MESSAGE_ID'],r['RAW_NS'],KINDS[kind][0],symbol.split('::')[-1]]
        if kind=='trd':
            base.extend([r['SIZE'],r['PRICE'],r['TRADE_ID'],r['SALE_FLAGS']])
        else:
            base.extend([r['PRICE'],r['SIZE'],r['RECORD_TYPE'],r['EVENT_FLAG'],r['BUY_SELL_FLAG']])
        rows.append(base)
    require(len(rows)==(KINDS[kind][1] if count is None else count),f'{kind}: incomplete query ({len(rows)} events)')
    return sorted(rows,key=lambda row:int(row[2]))

def check_location(locator,db,location,day=DAY):
    # Locator is a sequence of XML-like elements, sometimes with unquoted fields.
    text=re.sub(r'<!--.*?-->','',locator.read_text(),flags=re.S)
    entries=re.findall(r'<db\s+([^>]+)>(.*?)</db>',text,re.I|re.S)
    def attrs(tag):
        return {k.lower():v for k,v in re.findall(r'(\w+)\s*=\s*"([^"]*)"',tag)}
    hits=[(attrs(h),body) for h,body in entries if attrs(h).get('id')==db]
    require(len(hits)==1,'Need exactly one registered database '+db)
    head,body=hits[0]
    require(head.get('tick_timestamp_type')=='NANOS','Need nanosecond timestamps')
    places=[attrs(x) for x in re.findall(r'<location\s+([^>]+)>',body,re.I)]
    require(len(places)==1,'Expected a dedicated single-location archive')
    loc=places[0]
    require(loc.get('access_method')=='file' and Path(loc['location']).resolve()==location.resolve(),
            'Archive path does not match locator')
    tomorrow=datetime.datetime.strptime(day,'%Y%m%d')+datetime.timedelta(days=1)
    require(loc['start_time']<=day+'000000' and loc['end_time']>=tomorrow.strftime('%Y%m%d000000'),'Date outside archive')
    require(location.is_dir() and os.access(location,os.W_OK) and not any(location.iterdir()),
            'Load requires an empty, writable, dedicated archive. Use verify for existing data.')

def cli_query(work,ot,env,context,symbol,chain,start,end):
    (work/'symbols').write_text(symbol+'\n')
    (work/'chain').write_text(chain+' events\n')
    proc=subprocess.run([ot/'bin/tickdb_query.exe','-context',context,'-symbols','symbols',
                         '-aggrs','chain','-s',start,'-e',end,'-timezone','UTC']+(['-readable_time'] if chain.startswith('PASSTHROUGH;') else []),
                        cwd=work,env=env,capture_output=True,text=True,timeout=180)
    require(proc.returncode==0 and 'Exception was thrown' not in proc.stdout+proc.stderr
            and 'ERROR:' not in proc.stdout+proc.stderr,
            (proc.stderr+proc.stdout)[:800] or 'CLI failed')
    return proc.stdout

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['check','load','verify','book'],nargs='?',default='check')
    p.add_argument('--db',default='IEX')
    p.add_argument('--archive',type=Path,help='Dedicated empty directory confirmed by lab admin')
    p.add_argument('--context',default='REMOTE')
    args=p.parse_args()
    require(re.fullmatch('[A-Za-z][A-Za-z0-9_]*',args.db),'Invalid database name')
    ot=Path(os.environ.get('OT','/onetick/Linux64bit/one_market_data/one_tick'))
    cfg=Path(os.environ.get('ONE_TICK_CONFIG','/onetick/client_data/config/one_tick_config.txt')).resolve()
    require(os.access(cfg,os.R_OK),f'Cannot read {cfg}')
    env=dict(os.environ,ONE_TICK_CONFIG=str(cfg))
    env['LD_LIBRARY_PATH']=os.pathsep.join(filter(None,[str(ot/'bin'),str(ot/'lib'),env.get('LD_LIBRARY_PATH')]))
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        def query(symbol,chain,start,end):
            return cli_query(work,ot,env,args.context,symbol,chain,start,end)
        if args.action=='check':
            result=query('FULL_DEMO_L1::IBM','NUM_TICKS;TRD','20050103143000','20050103210000')
            print(result[:600])
            require('TIMESTAMP' in result,'No query descriptor returned')
            print('Demo query answered. This does not establish IEX access.')
            return
        with zipfile.ZipFile(sys.argv[0]) as z:
            for name in ['format.cfg','generic',*[file(k) for k in KINDS]]:
                z.extract(name,work)
            reference=json.loads(z.read('reference.json'))
        raw=get(work)
        require(audit(raw)==reference,'Bundled input changed')
        symbol=args.db+'::AAPL'
        if args.action=='load':
            require(args.archive is not None,'Specify --archive with the approved empty path')
            check_location(cfg.parent/'locator.server',args.db,args.archive)
            fmt=work/'format.cfg'
            fmt.write_text(re.sub(r'(?m)^config=.*$',f'config={work}/generic',fmt.read_text()))
            write(work/'book.csv','prl',normalize(raw['prl']))
            # All three tick types in one invocation. Never append, overwrite or retry automatically.
            subprocess.run([ot/'bin/ascii_loader_daily.exe','-dbname',args.db,'-datadate',DAY,
                            '-format',fmt,'-files',file('trd'),file('prl'),'book.csv'],cwd=work,env=env,check=True)
            print('Loader exited successfully. If verification fails, rerun verify only.')
        def verify_book():
            text=query(symbol,'OB_SNAPSHOT_FLAT(MAX_LEVELS=1,BUCKET_INTERVAL=1,BUCKET_INTERVAL_UNITS=SECONDS);PRL',
                       DAY+'150000',DAY+'150500')
            checked=compare(text,raw['prl'],symbol)
            print(f'Native OneTick book: {checked} snapshots matched, 10:00–10:05 ET')
            return checked
        if args.action=='book':
            verify_book()
            return
        returned={}
        for k,(tick,_) in KINDS.items():
            tick='IEX_LEVELS' if k=='prl' else tick
            text=query(symbol,'PASSTHROUGH;'+tick,DAY+'000000','20261104000000')
            returned[k]=decode(text,k,symbol)
            require(returned[k]==raw[k],k+' differs from parser output')
            write(work/file(k),k,returned[k])
        evidence=audit(returned)
        evidence['native_snapshots']=verify_book()
        evidence.update(backend='OneTick CLI',symbol_query=symbol,context=args.context,
                        utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
        with zipfile.ZipFile('verified-iex.zip','x',zipfile.ZIP_DEFLATED) as z:
            z.writestr('evidence.json',json.dumps(evidence))
            for k in KINDS:
                z.write(work/file(k),file(k))
        print('Verified all 113197 rows. Return verified-iex.zip to the Mac.')

if __name__=='__main__':
    main()
