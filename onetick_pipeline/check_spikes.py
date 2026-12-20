"""Read-only replay of a verified Strategy Lab result. No OneTick reload."""
import json
from datetime import datetime
from pathlib import Path
import runpy
import sys
from zoneinfo import ZoneInfo

app = Path(__file__).resolve().with_name('iex-lab.pyz')
sys.path.insert(0, str(app))
lab = runpy.run_path(str(app))
from config import Config
from profit_target_extension import ProfitTargetEngine, check_engine, replay_engine

def clock(ns):
    return datetime.fromtimestamp(ns//10**9, ZoneInfo('America/New_York')).strftime('%H:%M:%S')+f'.{ns%10**9:09d}'


class Trace(ProfitTargetEngine):
    def _mark(self, ts):
        super()._mark(ts)
        if self.mid2 is None or not self.start <= ts < self.start+60*10**9:
            return
        price, source = self._reference(ts)
        snap = self.snap
        self.trace.append((ts, self.net(), self._limit_pnl(ts), self.inventory,
                           snap.bid, snap.ask, self.mid2, price, source, len(self.fills),
                           self.strategy.breach_since))


def main():
    path=Path(sys.argv[1]) if len(sys.argv)>1 else Path('/student_work/astew24/20250430-AAPL-j211xmmo/verified-9yjsrxkt')
    if path.is_file():
        import zipfile
        with zipfile.ZipFile(path) as z:
            src=json.loads(z.read('evidence.json'))
    else:
        doc=json.loads((path/'SUCCESS.json').read_text())
        src=doc['source']
    start,events=lab['tape'](path,src['session'])
    e=Trace(start,start+3570*10**9,start+3600*10**9,Config())
    e.trace=[]
    replay_engine(events,e,e.end)
    check_engine(e,e.cfg)
    if path.is_dir():
        expected=doc['strategies']['profit_target']
        if (len(e.fills),e.net()/10000)!=(expected['fills'],expected['net_pnl']):
            raise ValueError('Replay differs from saved run')
    print(src['symbol'],src['session'],'final',e.net()/10000,'fills',len(e.fills))
    print('First minute ET | P&L in USD | prices in USD')
    rows=e.trace
    if rows:
        i=min(range(len(rows)),key=lambda j:rows[j][1])
        limit=e.cfg.loss_limit_px4
        first=i
        while first and rows[first-1][1]<=limit:
            first-=1
        after=next((j for j in range(i+1,len(rows)) if rows[j][1]>limit),len(rows))
        print('Midpoint marks <= -25:',sum(r[1]<=limit for r in rows),
              'of which risk P&L > -25:',sum(r[1]<=limit<r[2] for r in rows))
        for j in sorted({first-1,first,i,after}):
            if not 0<=j<len(rows):
                continue
            ts,net,risk,q,b,a,m,p,source,n,since=rows[j]
            print('LOW' if i==j else '   ',clock(ts),f'chart={net/1e4:.4f} risk={risk/1e4:.4f}',
                  f'qty={q} fills={n} bid={b/100 if b else None} ask={a/100 if a else None}',
                  f'mid={m/200} riskRef={source}@{p/1e4} breach_ms={(ts-since)/1e6 if since is not None else "off"}')
    if e.halt:
        h=e.halt
        print('HALT',clock(h['ts']),'breach began',clock(h['breach_since']),h)
    else:
        print('No loss halt')
    print('Profit exit',e.profit_stop)

if __name__=='__main__':
    main()
