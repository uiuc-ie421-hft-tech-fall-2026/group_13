"""FIN556 weekly CLI and private historical strategy viewer."""
import argparse
import csv
from datetime import timedelta
from functools import lru_cache
import gzip
import hashlib
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import io
import json
import os
from pathlib import Path
import re
import secrets
import sys
import threading
import zipfile

import iex_week
import session
from feed import HEAD, file, require
from config import Config
from engine import Engine
from profit_target_extension import ProfitTargetEngine, check_engine

LIMITS = dict(target=(0,500),loss=(1,1000),size=(1,500),limit=(1,1000),spread=(1,10),skew=(0,10))


def settings(params):
    require(set(params)==set(LIMITS),'Missing strategy parameter')
    for name,(low,high) in LIMITS.items():
        v=params[name]
        require(type(v) is int and low<=v<=high,'Invalid '+name)
    require(params['size']<=params['limit'],'Quote size exceeds inventory limit')
    return Config(base_size=params['size'],inventory_limit=params['limit'],
                  half_spread_ticks=params['spread'],max_inventory_ticks=params['skew'],
                  loss_limit_px4=-10000*params['loss'])


def checked(reader,kind,source):
    require(next(reader)==HEAD[kind],'Unexpected schema')
    digest=hashlib.sha256()
    for row in reader:
        digest.update((','.join(row)+'\n').encode())
        yield row
    require(digest.hexdigest()==source['sha256'][kind],'Query export changed')


@lru_cache(maxsize=1)
def tape(path,day):
    start=int(session.times(day)[1].timestamp())*session.NS
    def rows(kind):
        if path.is_file():
            with zipfile.ZipFile(path) as z:
                src=json.loads(z.read('evidence.json'))
                with z.open(file(kind,day)) as stream:
                    yield from checked(csv.reader(io.TextIOWrapper(stream)),kind,src)
        else:
            src=json.loads((path/'SUCCESS.json').read_text())['source']
            with gzip.open(path/(file(kind,day)+'.gz'),'rt') as stream:
                yield from checked(csv.reader(stream),kind,src)
    return start,session.build_tape({k:rows(k) for k in HEAD},start)


class DisplayTrace:
    """Observe the engine at its own marks, including reference-only changes."""
    def __init__(self,*args):
        super().__init__(*args)
        self.points=[]
        self.previous=None
        self.trigger=None

    def _record(self,ts):
        super()._record(ts)
        snap=self.snap
        price,source=self._reference(ts)
        values=(self._limit_pnl(ts)/10000,self.inventory,self.net()/10000,
                snap.bid if snap else None,snap.ask if snap else None,source,price/10000)
        if values!=self.previous or ts==self.end:
            self.points.append([(ts-self.start)/session.NS,*values])
            self.previous=values

    def _log(self,ts,event,o=None,note=""):
        if event=='TAKE_PROFIT':
            self.trigger=(self.snap.bid if self.inventory>0 else self.snap.ask,
                          len(self.fills),len(self.log))
        super()._log(ts,event,o,note)

    def exit_audit(self):
        if self.trigger is None:
            return None
        ticks,first,idx=self.trigger
        stop=self.profit_stop
        fills=self.fills[first:]
        quantity=sum(f['qty'] for f in fills)
        signed=sum(f['qty']*(1 if f['side']=='SELL' else -1) for f in fills)
        impact=sum((round(f['price']*100)-ticks)*f['qty']*(1 if f['side']=='SELL' else -1)
                   for f in fills)
        estimate=stop['estimated_liquidation_net']
        if not self.inventory:
            require(signed==stop['inventory'] and round(estimate*10000)+impact*100==self.net(),
                    'Exit fills do not reconcile with target estimate')
        return dict(time=(stop['ts']-self.start)/session.NS,quantity=stop['inventory'],
                    quote=ticks/100,estimate=estimate,closed=quantity,remaining=self.inventory,
                    impact=impact/100,final=self.net()/10000,
                    reprices=sum(r[1]=='CANCEL' and r[-1]=='REPRICE' for r in self.log[idx:]),
                    delay=(fills[-1]['ts']-stop['ts'])/session.NS if fills else 0,
                    avg=sum(f['price']*f['qty'] for f in fills)/quantity if quantity else None)


class DisplayEngine(DisplayTrace,Engine):
    pass


class DisplayTarget(DisplayTrace,ProfitTargetEngine):
    pass


def simulate(path,day,params):
    cfg=settings(params)
    start,events=tape(path,day)
    end=start+3600*session.NS
    args=(start,end-30*session.NS,end)
    trial=DisplayTarget(*args,cfg,params['target']) if params['target'] else DisplayEngine(*args,cfg)
    engines=[DisplayEngine(*args,Config()),trial]
    cursors=[[0,0,0] for _ in engines]
    def secs(ts):
        return (ts-start)/session.NS
    def chunk(engine,pos):
        history,fills,log=pos
        points=engine.points[history:]
        trades=[[secs(f['ts']),f['side'],f['qty'],f['price'],f['kind'],f['trade_print']] for f in engine.fills[fills:]]
        stops=[[secs(r[0]),r[1]] for r in engine.log[log:] if r[1] in ('HALT','TAKE_PROFIT')]
        pos[:]=len(engine.points),len(engine.fills),len(engine.log)
        return dict(points=points,fills=trades,stops=stops)
    i=0
    for seconds in range(60,3601,60):
        while i<len(events) and events[i][0]<=start+seconds*session.NS:
            t,_,kind,*data=events[i]
            for e in engines:
                (e.on_prl if kind=='PRL' else e.on_trade)(t,*data)
            i+=1
        if seconds==3600:
            for e in engines:
                e.advance(end)
                check_engine(e,e.cfg)
        parts=[chunk(e,c) for e,c in zip(engines,cursors)]
        if seconds==3600:
            for e,part in zip(engines,parts):
                part['close']=[e.net()/10000]
                audit=e.exit_audit()
                if audit:
                    part['audit']=[audit]
        yield dict(until=seconds,series=parts)


def serve(available,html):
    simulation_lock=threading.Lock()
    token='/'+secrets.token_urlsafe(24)+'/'
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def begin(self,mime):
            self.send_response(200)
            self.send_header('Content-Type',mime)
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('X-Frame-Options','DENY')
            self.end_headers()

        def do_GET(self):
            if self.headers.get('Host')!=host:
                return self.send_error(403)
            if self.path==token:
                self.begin('text/html; charset=utf-8')
                self.wfile.write(html)
            elif self.path==token+'sessions':
                self.begin('application/json')
                self.wfile.write(json.dumps({d:v[0] for d,v in available().items()},default=str).encode())
            else:
                self.send_error(404)

        def do_POST(self):
            if (self.path!=token+'simulate' or self.headers.get('Host')!=host or
                    self.headers.get('Origin')!='http://'+host):
                return self.send_error(403)
            self.begin('application/x-ndjson')
            def send(data):
                self.wfile.write((json.dumps(data)+'\n').encode())
            try:
                length=int(self.headers['Content-Length'])
                require(0<length<=1024,'Invalid request')
                body=json.loads(self.rfile.read(length))
                day=body['day']
                with simulation_lock:
                    for part in simulate(available()[day][1],day,body['params']):
                        send(part)
            except (BrokenPipeError,ConnectionResetError):
                pass
            except Exception as exc:
                send(dict(error=str(exc) or type(exc).__name__))

    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        host='127.0.0.1:'+str(server.server_port)
        print('Open in the browser on this machine. Ctrl+C closes the dashboard.\nhttp://'+host+token,flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    if sys.argv[1:2] not in (['week'],['view'],['preview'],['compare']):
        return session.main()
    require(__debug__,'Run without -O')
    os.umask(0o077)
    with zipfile.ZipFile(sys.argv[0]) as app:
        html=app.read('lab.html')
    if sys.argv[1]=='preview':
        path=Path(sys.argv[2]).resolve()
        with zipfile.ZipFile(path) as z:
            src=json.loads(z.read('evidence.json'))
        serve(lambda:{src['session']:({'symbol':src['symbol']},path)},html)
        return
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['week','view','compare'])
    parser.add_argument('date')
    parser.add_argument('symbol',type=str.upper)
    parser.add_argument('--exchange',type=str.upper,choices=['IEX','NASDAQ'],default='IEX')
    parser.add_argument('--no-ui',action='store_true')
    args=parser.parse_args()
    venue=args.exchange
    html=html.replace(b'IEX via OneTick',venue.encode()+b' via OneTick')
    day=session.times(args.date.replace('-',''))[0].date()
    monday=day-timedelta(days=day.weekday())
    require(re.fullmatch(r'[A-Z0-9][A-Z0-9.-]{0,7}',args.symbol),'Invalid symbol')
    root=session.ROOT
    require(root.is_dir(),f'Need {root}')
    if args.mode=='compare':
        return iex_week.compare(root,Path(sys.argv[0]).resolve(),day.strftime('%Y%m%d'),args.symbol)
    def run():
        return iex_week.run(root,Path(sys.argv[0]).resolve(),monday,args.symbol,venue)
    if args.no_ui:
        require(args.mode=='week','Use week with --no-ui')
        sys.exit(0 if run() else 1)
    if args.mode=='week':
        threading.Thread(target=run,daemon=False).start()
    @lru_cache(maxsize=32)
    def load(path,d):
        return iex_week.read_result(path,d,args.symbol,venue)
    def available():
        results={}
        for i in range(5):
            d=(monday+timedelta(days=i)).strftime('%Y%m%d')
            files=root.glob(iex_week.prefix(venue)+f'{d}-{args.symbol}-*/verified-*/SUCCESS.json')
            for f in sorted(files,key=lambda p:p.stat().st_mtime,reverse=True):
                try:
                    results[d]=(load(f.parent,d),f.parent)
                    break
                except (KeyError,ValueError,OSError,TypeError):
                    continue
        return results
    serve(available,html)


if __name__=='__main__':
    main()
