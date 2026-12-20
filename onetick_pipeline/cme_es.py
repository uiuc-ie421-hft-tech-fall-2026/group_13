"""ES channel 310 pilot, deliberately limited to the April 30 capture."""
import argparse, csv, io, json, os, re, shlex, subprocess, sys, tempfile, zipfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET
import exchanges, feed, session, vm
from feed import require

DAY='20250430'
# GLBX.MDP3 definitions example https://www.databento.tech/docs/examples/symbology/parent-symbology
ID,SYMBOL='4916','ESM5'
SRC=Path('/db_pcaps/glbx_pcaps/20250430/dc3-glbx-a-20250430T140000.pcap.zst')
EXTRA={'trd':['SEC_ID','ORDERS_COUNT','RPT_SEQ','WIRE_ID'],
       'prl':['SEC_ID','DEPTH_RANK','ORDERS_COUNT','BOOK_TYPE','RPT_SEQ','WIRE_ID']}

def capture(w,source,env):
    c=ET.parse(w/'channel.xml').getroot()
    require((c.get('id'),c.findtext('ip'),c.findtext('port'))==('310IA','224.0.31.1','14310'),'Review changed config.xml')
    rule='udp dst port 14310 and dst host 224.0.31.1'
    path=w/'310IA.pcap'
    reader=['tcpdump','--time-stamp-precision=nano','-r','-']
    if source:
        subprocess.run([*reader[:-1],source,'-w',path,rule],env=env,check=True)
    else:
        with subprocess.Popen(['zstd','-dc',SRC],stdout=subprocess.PIPE,env=env) as z:
            with subprocess.Popen([*reader,'-c','8000000','-w','-'],stdin=z.stdout,stdout=subprocess.PIPE,env=env) as p:
                z.stdout.close()
                subprocess.run([*reader,'-w',path,rule],stdin=p.stdout,env=env,check=True)
                require(p.wait()==0,'Capture read failed')
            require(z.wait() in (0,-13,141),'Decompression failed')
    require(path.stat().st_size>24,'No channel 310IA traffic')
    return path

def normalize(w,log):
    counts=re.search(r'rows: trd (\d+) prl (\d+)',log)
    require(counts and re.search(r'Channels: 1\s',log) and 'non-MDP UDP packets: 0' in log,'Invalid CME input')
    data={}
    for i,k in enumerate(EXTRA):
        rows=[]
        with (w/f'native_{k}.csv').open() as f:
            reader=csv.reader(f)
            header=next(reader)
            for r in reader:
                n=len(feed.HEAD[k])
                require(r[n]==ID and r[5] in (ID,SYMBOL),'Unexpected contract')
                if k=='prl' and r[14]=='I':
                    continue
                require(r[4]==feed.KINDS[k][0] and (k=='trd' or r[14]=='O'),'Unsupported event or reset')
                col=7 if k=='trd' else 6
                px=Decimal(r[col])/100
                require(px>0 and px%Decimal('.25')==0,'Invalid ES tick')
                r[col]=format(px,'.6f')
                r[5]=SYMBOL
                r.append(r[2])
                r[2]=str(2*len(rows)+1+i)
                if not r[n+(1 if k=='trd' else 2)]:
                    r[n+(1 if k=='trd' else 2)]='-1'
                rows.append(r)
        with (w/feed.file(k,DAY)).open('w') as f:
            wr=csv.writer(f,lineterminator='\n')
            wr.writerow(header+['Wire ID'])
            wr.writerows(rows)
        data[k]=rows
        with (w/f'native_{k}.csv').open() as f:
            require(sum(1 for _ in f)-1==int(counts[i+1]),'Parser count mismatch')
    feed.session_audit({k:[r[:len(feed.HEAD[k])] for r in rows] for k,rows in data.items()},
                       DAY,SYMBOL,1745971200)
    return data

def load(w,env,data):
    session.configure(w,'CME')
    vm.check_location(w/'locator.server','CME',w/'archive',DAY)
    extend_schema(w)
    with (w/'load.log').open('w') as log:
        subprocess.run([session.OT/'bin/ascii_loader_daily.exe','-dbname','CME','-datadate',DAY,
            '-format',w/'format.cfg','-files',*[feed.file(k,DAY) for k in data]],
            cwd=w,env=env,check=True,stdout=log,stderr=subprocess.STDOUT)
    return verify_cme(w,env,data)

def extend_schema(w):
    generic=w/'generic'
    s=generic.read_text()
    for k,marker in [('trd','type CME_LEVELS'),('prl','type[s] PRL')]:
        fields=''.join('field '+name+(' string[1]' if name=='BOOK_TYPE' else ' long')+
                       f' = ( get {i} )\n' for i,name in enumerate(EXTRA[k],len(feed.HEAD[k])))
        require(s.count(marker)==1,'Schema mismatch')
        s=s.replace(marker,fields+'\n'+marker)
    generic.write_text(s)

def verify_cme(w,env,data,db='CME',symbol=SYMBOL,day=DAY):
    from datetime import timedelta
    end=(datetime.strptime(day,'%Y%m%d')+timedelta(days=1)).strftime('%Y%m%d000000')
    key=db+'::'+symbol
    returned={}
    for k,tick in [('trd','T'),('prl','CME_LEVELS')]:
        text=vm.cli_query(w,session.OT,env,'DEFAULT',key,'PASSTHROUGH;'+tick,
                          day+'000000',end)
        rows=vm.decode(text,k,key,len(data[k]))
        extra={}
        for r in csv.reader(io.StringIO(text)):
            if not r or r[0].startswith('DATA_QUALITY_CHANGE'): continue
            if r[0]=='TIMESTAMP':
                header=r
                continue
            item=dict(zip(header,r))
            extra[item['MESSAGE_ID']]=[item[f] for f in EXTRA[k]]
        for a,b in zip(rows,data[k]):
            a.extend(extra[a[2]])
            require(a==b,f'{k} round trip mismatch {a} vs {b}')
        returned[k]=rows
        print('Verified',len(rows),tick,flush=True)
    return returned

def quotes(rows):
    # Mid-session start. Unknown ranks stay unknown until observed.
    sides=[[None]*10 for _ in range(2)]
    for r in rows:
        side=sides[int(r[10])]
        pos=int(r[12])-1
        require(0<=pos<10,'Invalid depth')
        val=(int(Decimal(r[6])*4),int(r[7]))
        action=r[8]
        if action=='N':
            side.insert(pos,val)
            side.pop()
        elif action=='D':
            side.pop(pos)
            side.append(None)
        elif action in ('C','O'):
            side[pos]=val
        else:
            raise ValueError('Unsupported action '+action)
        b,a=sides[0][0],sides[1][0]
        if r[9]=='1' and b and a and b[1]>0 and a[1]>0 and b[0]<a[0]:
            yield int(r[0]),b[0],a[0]

def simulate(q,hold):
    # Buy one at the first observed complete two-sided quote, exit at bid.
    t,b,entry=q[0]
    end=next(i for i,x in enumerate(q) if x[0]>=t+hold*10**9)
    return dict(entry_ns=t,exit_ns=q[end][0],entry=entry/4,exit=q[end][1]/4,
                gross_usd=(q[end][1]-entry)*12.5,final_inventory=0)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sample',type=Path,help='Existing uncompressed sample from the same interval')
    args=p.parse_args()
    if not os.access('/onetick/client_data/config/license.dat',os.R_OK):
        if os.environ.get('ES_SG'): raise PermissionError('Check onetick group')
        os.environ['ES_SG']='1'
        os.execlp('sg','sg','onetick','-c',shlex.join([sys.executable,*sys.argv]))
    os.umask(0o077)
    w=Path(tempfile.mkdtemp(dir=session.ROOT,prefix='CME-20250430-ESM5-'))
    print('Session',w,flush=True)
    env=dict(os.environ,TMPDIR=str(w),ONE_TICK_CONFIG=str(w/'one_tick_config.txt'),
             LD_LIBRARY_PATH=f'{session.OT}/bin:{session.OT}/lib',LOG_FILE_PATH=str(w/'logfile.log'))
    with zipfile.ZipFile(sys.argv[0]) as z:
        for name in z.namelist():
            if not name.endswith('.py'): z.extract(name,w)
    print('1/4 Filtering 310IA',flush=True)
    path=capture(w,args.sample,env)
    print('2/4 Evan PR37 • SecurityID 4916',flush=True)
    data=normalize(w,exchanges.decode(w,[path],ID,'CME',dict(env,LD_LIBRARY_PATH="")))
    print('3/4 OneTick load and query',flush=True)
    rows=load(w,env,data)
    print('4/4 ES replay',flush=True)
    q=list(quotes(rows['prl']))
    require(q and q[-1][0]-q[0][0]>=5*10**9,'Need five seconds of two-sided quotes')
    summary=dict(source=str(args.sample or SRC),channel='310IA',symbol=SYMBOL,security_id=ID,
        trades=len(rows['trd']),levels=len(rows['prl']),quotes=len(q),first_ns=q[0][0],last_ns=q[-1][0],
        examples={str(h):simulate(q,h) for h in [1,5]})
    (w/'summary.json').write_text(json.dumps(summary,indent=2))
    print(summary)
    points=[[(t-q[0][0])/1e9,b/4,a/4] for t,b,a in q]
    html=w/'replay.html'
    html.write_text(html.read_text().replace('QUOTES_DATA',json.dumps(points)))
    print(html.as_uri(),flush=True)

if __name__=='__main__': main()
