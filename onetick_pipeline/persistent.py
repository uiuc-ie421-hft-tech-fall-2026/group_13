"""Persistent private OneTick catalog. Publish verified daily partitions together."""
import argparse, csv, fcntl, gc, gzip, hashlib, json, os, re, shlex, shutil
import subprocess, sys, tempfile, zipfile
from datetime import datetime,timedelta
from pathlib import Path
import session, feed, book, vm, cme_es
from feed import require
from session import ROOT,OT,CONFIG

BASE=ROOT/'market-db'
EQ='EQUITIES'
FUT='FUTURES'

def tomorrow(day):
    return (datetime.strptime(day,'%Y%m%d')+timedelta(days=1)).strftime('%Y%m%d')

def record(path):
    path=path.resolve()
    require(path.is_relative_to(ROOT.resolve()),'Source must be under student_work')
    if (path/'SUCCESS.json').is_file():
        doc=json.loads((path/'SUCCESS.json').read_text())
        venue=doc.get('exchange','IEX')
        require(venue in ['IEX','NASDAQ'] and doc['native_snapshots']>=300 and
                doc['backend']=='OneTick DEFAULT','Need a verified equity session')
        src=doc['source']
        symbol=src['symbol']
        require(re.fullmatch('[A-Z0-9.]+',symbol),'Unsupported ticker')
        day=src['session']
        return dict(db=EQ,key=venue+'_'+symbol,venue=venue,day=day,symbol=symbol,
                    source=str(path),counts=[src['trades'],src['levels']],hashes=src['sha256'])
    doc=json.loads((path/'summary.json').read_text())
    require((doc['channel'],str(doc['security_id']),doc['symbol'])==('310IA','4916','ESM5')
            and doc['quotes']>0 and (path/'replay.html').is_file(),'Expected verified ES pilot')
    return dict(db=FUT,key='ESM5',venue='CME',day='20250430',symbol='ESM5',
                source=str(path),counts=[doc['trades'],doc['levels']],
                hashes={k:digest(path/feed.file(k,'20250430')) for k in feed.KINDS})

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''): h.update(block)
    return h.hexdigest()

def pilot():
    for venue,days in [('',('20250428','20250429','20250430','20250501','20250502')),('NASDAQ-',('20250430',))]:
        for day in days:
            paths=sorted(ROOT.glob(venue+day+'-AAPL-*/verified-*/SUCCESS.json'))
            require(paths,'Missing verified '+venue+day)
            yield paths[0].parent
    yield ROOT/'CME-20250430-ESM5-_4ae7zcy'

def merge(parts,records):
    changed=set()
    for r in records:
        day=r['day']
        require(re.fullmatch('[0-9]{8}',day) and tomorrow(day),'Invalid date')
        name=r['db']+'-'+day
        part=parts.setdefault(name,dict(db=r['db'],day=day,items={}))
        old=part['items'].get(r['key'])
        if old:
            require(old['hashes']==r['hashes'] and old['counts']==r['counts'],'Conflicting session '+name+' '+r['key'])
            continue
        part['items'][r['key']]=r
        changed.add(name)
    return sorted(changed)

def configure(folder,parts):
    lines=['<VERSION_INFO VERSION="2"/>','<DATABASES>']
    for db in (EQ,FUT):
        group=sorted((p for p in parts.values() if p['db']==db),key=lambda p:p['day'])
        if not group: continue
        lines.extend([f'<db ID="{db}" SYMBOLOGY="{db}" ARCHIVE_COMPRESSION_TYPE=NATIVE_PLUS_GZIP TICK_TIMESTAMP_TYPE="NANOS">','<LOCATIONS>'])
        for p in group:
            day=p['day']
            lines.append(f'<location access_method="file" location="{p["archive"]}" start_time="{day}000000" end_time="{tomorrow(day)}000000" />')
        lines.extend(['</LOCATIONS>','</db>'])
    loc=folder/'locator.server'
    loc.write_text('\n'.join(lines+['</DATABASES>','']))
    cfg,n=re.subn(r'(?m)^DB_LOCATOR\.DEFAULT=.*$',f'DB_LOCATOR.DEFAULT="{loc}"',CONFIG.read_text())
    require(n==1,'Expected one DEFAULT locator')
    cfg=re.sub(r'(?m)^SERVER_LOG_DIR=.*$',f'SERVER_LOG_DIR="{folder}"',cfg)
    (folder/'one_tick_config.txt').write_text(cfg)

def environment(folder,tmp):
    return dict(os.environ,ONE_TICK_CONFIG=str(folder/'one_tick_config.txt'),TMPDIR=str(tmp),
                LOG_FILE_PATH=str(tmp/'logfile.log'),LD_LIBRARY_PATH=f'{OT}/bin:{OT}/lib')

def source(r):
    p=Path(r['source'])
    day=r['day']
    if r['db']==FUT:
        data={}
        for k in feed.KINDS:
            f=p/feed.file(k,day)
            require(digest(f)==r['hashes'][k],'CME input changed')
            with f.open() as stream:
                reader=csv.reader(stream)
                next(reader)
                data[k]=list(reader)
            require(all(row[5]=='ESM5' and row[len(feed.HEAD[k])]=='4916' and
                        1745971200<=int(row[0])//10**9<1746057600 for row in data[k]),'Wrong CME identity')
    else:
        data={k:feed.read(p,k,day) for k in feed.KINDS}
        audit=feed.session_audit(data,day,r['symbol'],int(session.times(day)[0].timestamp()))
        require(audit['sha256']==r['hashes'],'Source digest mismatch '+str(p))
        for rows in data.values():
            for row in rows: row[5]=r['key']
    require([len(data[k]) for k in feed.KINDS]==r['counts'],'Source count mismatch')
    return data

def stage(tmp,r):
    data=source(r)
    files=[]
    for k in feed.KINDS:
        file=tmp/(r['key']+'_'+k+'.csv')
        if r['db']==FUT:
            shutil.copyfile(Path(r['source'])/feed.file(k,r['day']),file)
        else:
            feed.write(file,k,data[k])
        files.append(file)
    if r['db']==EQ:
        file=tmp/(r['key']+'_book.csv')
        feed.write(file,'prl',book.normalize(data['prl']))
        files.append(file)
    return files

def build(part):
    day,db=part['day'],part['db']
    folder=Path(tempfile.mkdtemp(dir=BASE,prefix=db+'-'+day+'-'))
    archive=folder/'archive'
    archive.mkdir()
    part['archive']=str(archive)
    configure(folder,{'new':part})
    vm.check_location(folder/'locator.server',db,archive,day)
    with zipfile.ZipFile(sys.argv[0]) as z:
        for name in ['format.cfg','generic']: z.extract(name,folder)
    fmt=folder/'format.cfg'
    fmt.write_text(re.sub(r'(?m)^config=.*$',f'config={folder}/generic',fmt.read_text()))
    generic=folder/'generic'
    generic.write_text(generic.read_text().replace('IEX_LEVELS',('CME' if db==FUT else EQ)+'_LEVELS'))
    if db==FUT: cme_es.extend_schema(folder)
    print('Loading',db,day,*part['items'],folder,flush=True)
    with tempfile.TemporaryDirectory(dir=folder) as d:
        tmp=Path(d)
        files=[f for r in part['items'].values() for f in stage(tmp,r)]
        with (folder/'load.log').open('w') as log:
            subprocess.run([OT/'bin/ascii_loader_daily.exe','-dbname',db,'-datadate',day,'-format',fmt,'-files',*files],
                           env=environment(folder,tmp),cwd=tmp,stdout=log,stderr=subprocess.STDOUT,check=True)

def verify(folder,part):
    for r in part['items'].values():
        print('Checking',part['day'],r['key'],r['counts'],flush=True)
        with tempfile.TemporaryDirectory(dir=BASE) as d:
            tmp=Path(d)
            env=environment(folder,tmp)
            if part['db']==EQ:
                _,count=session.verify(tmp,env,r['day'],r['key'],source(r),EQ)
                del _
                r['snapshots']=count
            else:
                rows=cme_es.verify_cme(tmp,env,source(r),FUT,r['key'],r['day'])
                r['quotes']=sum(1 for _ in cme_es.quotes(rows['prl']))
                require(r['quotes']==json.loads((Path(r['source'])/'summary.json').read_text())['quotes'],'CME replay mismatch')
            gc.collect()
        print('PASS',r['key'],r.get('snapshots',r.get('quotes')),flush=True)

def catalog():
    current=BASE/'current'
    if not current.is_symlink():
        require(not current.exists(),'Unexpected catalog path')
        return None,{}
    version=current.resolve(strict=True)
    return version,json.loads((version/'catalog.json').read_text())

def publish(paths):
    with (BASE/'writer.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        _,parts=catalog()
        changed=merge(parts,map(record,paths))
        if not changed:
            print('Already current. No writes to archives.')
            return
        for name in changed: build(parts[name])
        version=Path(tempfile.mkdtemp(dir=BASE,prefix='version-'))
        configure(version,parts)
        for name in changed: verify(version,parts[name])
        (version/'catalog.json').write_text(json.dumps(parts,indent=2,sort_keys=True))
        pending=BASE/(version.name+'.next')
        pending.symlink_to(version)
        pending.replace(BASE/'current')
        print('Published',version,flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['pilot','add','list','verify','query'])
    p.add_argument('args',nargs='*')
    a=p.parse_args()
    os.umask(0o077)
    require(ROOT.is_dir(),'Run on FIN556')
    if a.action!='list' and not os.access(CONFIG.parent/'license.dat',os.R_OK):
        require(not os.environ.get('DB_SG'),'Run newgrp onetick')
        os.environ['DB_SG']='1'
        os.execlp('sg','sg','onetick','-c',shlex.join([sys.executable,*sys.argv]))
    BASE.mkdir(exist_ok=True)
    require(BASE.resolve()==BASE and BASE.stat().st_uid==os.getuid(),'Unsafe catalog directory')
    if a.action=='pilot': return publish(pilot())
    if a.action=='add':
        require(a.args,'Supply verified session directories')
        return publish(map(Path,a.args))
    version,parts=catalog()
    require(version,'No published catalog')
    if a.action=='list':
        for name,part in sorted(parts.items()):
            for key,r in part['items'].items(): print(name,key,*r['counts'])
    elif a.action=='verify':
        for part in parts.values(): verify(version,part)
    else:
        key,tick,start,end=a.args
        db,symbol=key.split('::')
        require(any(p['db']==db and symbol in p['items'] for p in parts.values()),'Unknown symbol')
        require(tick in ('T',('CME' if db==FUT else EQ)+'_LEVELS') or (db==EQ and tick=='BBO'),'Unknown tick type')
        require(len(start)==len(end)==14 and datetime.strptime(start,'%Y%m%d%H%M%S')<datetime.strptime(end,'%Y%m%d%H%M%S'),'Use UTC YYYYMMDDhhmmss')
        chain='OB_SNAPSHOT_FLAT(MAX_LEVELS=1,BUCKET_INTERVAL=1,BUCKET_INTERVAL_UNITS=SECONDS);PRL' if tick=='BBO' else 'PASSTHROUGH;'+tick
        with tempfile.TemporaryDirectory(dir=BASE) as d:
            tmp=Path(d)
            print(vm.cli_query(tmp,OT,environment(version,tmp),'DEFAULT',key,chain,start,end),end='')

if __name__=='__main__': main()
