"""Pinned IEX session contract. Shared by the local runner and FIN556 bundle."""
import csv
import gzip
import hashlib
from decimal import Decimal

DAY = '20261103'
KINDS = {'trd':('T',37651), 'prl':('PRL',75546)}
BASE = 'Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,'
HEAD = {'trd':(BASE+'Size,Price,Trade ID,Sale Condition').split(','),
        'prl':(BASE+'Price,Size,Record Type,Flag,ASK').split(',')}

def require(ok, why):
    if not ok:
        raise ValueError(why)

def file(kind,day=DAY):
    return f'{day}_{kind}.csv'

def read(folder, kind, day=DAY):
    path = folder/file(kind,day)
    if not path.exists():
        path = path.with_suffix('.csv.gz')
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path,'rt',newline='') as src:
        reader = csv.reader(src)
        require(next(reader)==HEAD[kind], f'Unexpected columns in {path}')
        return list(reader)

def write(path, kind, rows):
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path,'wt',newline='') as out:
        writer = csv.writer(out,lineterminator='\n')
        writer.writerow(HEAD[kind])
        writer.writerows(rows)

def session_audit(feed,day,symbol,midnight):
    ids = set()
    hashes = {}
    for k,(tick,n) in KINDS.items():
        rows = feed[k]
        require(rows, f"No {k} rows for {symbol} on {day}")
        digest = hashlib.sha256()
        last = 0
        for row in rows:
            mid = int(row[2])
            require(len(row)==len(HEAD[k]) and row[4:6]==[tick,symbol] and
                    last<mid and mid not in ids, f'Bad {k} event {mid}')
            require(all(midnight <= int(row[j])//10**9 < midnight+86400 for j in (0,1,3)),
                    f'Wrong date for {mid}')
            ids.add(mid)
            last = mid
            digest.update((','.join(row)+'\n').encode())
        hashes[k] = digest.hexdigest()
    volume = sum(int(r[6]) for r in feed['trd'])
    vwap = sum(int(r[6])*Decimal(r[7]) for r in feed['trd'])/volume
    return dict(session=day,symbol=symbol,trades=len(feed['trd']),levels=len(feed['prl']),
                shares=volume,vwap=str(round(vwap,6)),sha256=hashes)

def audit(feed):
    for k,(_,n) in KINDS.items():
        require(len(feed[k])==n,f'{k}: expected {n} rows, got {len(feed[k])}')
    result=session_audit(feed,DAY,'AAPL',1793664000)
    require(result['shares']==1814925 and result['vwap']=='330.523611','AAPL totals differ')
    return result

def get(folder):
    return {k:read(folder,k) for k in KINDS}
