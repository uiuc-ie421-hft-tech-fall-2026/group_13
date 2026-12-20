"""Convert IEX per-price deletes to native PRLs and audit CLI book samples."""
import csv
import io
from decimal import Decimal
from feed import require

SCHEMA = """
type[s] PRL = ( value_eq 4 BOOK )
field[k] PRICE double = ( get 6 )
field SIZE int = ( get 7 )
field RECORD_TYPE string[1] = ( get 8 )
field BUY_SELL_FLAG int = ( get 10 )
field TICK_STATUS int = ( const 0 )
field DELETED_TIME nsectime = ( const 0 )
"""

def normalize(rows):
    # One initial empty book. Never turn an IEX single-level deletion into a reset.
    yield [str(int(rows[0][0])-1000000),'0','0','0','BOOK',rows[0][5],'0','0','Z','0','0']
    for row in rows:
        require((row[8]=='Z' and int(row[7])==0) or (row[8]=='R' and int(row[7])>0),
                f'Unexpected IEX level action {row[2]}')
        yield [*row[:4],'BOOK',*row[5:8],'R',*row[9:]]

def compare(text, source, symbol, start=1793718000):
    observed={}
    header=None
    for row in csv.reader(io.StringIO(text)):
        if not row:
            continue
        if row[0]=='TIMESTAMP':
            header=row
            continue
        if row[0].startswith('DATA_QUALITY_CHANGE'):
            require('MISSING' not in row,'Book coverage missing')
            continue
        require(header and len(row)==len(header) and row[-2:]==[symbol,'events'],'Unexpected book output')
        values=dict(zip(header,row))
        stamp=int(row[0])
        second,part=divmod(stamp,10**9 if stamp>=10**18 else 1000)
        require(not part and second not in observed and start<=second<=start+300,'Invalid bucket timestamp')
        observed[second]=tuple(Decimal(values[side+'_'+field+'1'])
                               for side in ('BID','ASK') for field in ('PRICE','SIZE'))
    require(len(observed)>=300 and max(observed)-min(observed)+1==len(observed),'Incomplete book window')
    bids,asks={},{}
    i=0
    for second,actual in sorted(observed.items()):
        while i<len(source) and int(source[i][0])<=second*10**9:
            r=source[i]
            levels=(bids,asks)[int(r[10])]
            px=Decimal(r[6])
            if r[8]=='Z':
                levels.pop(px,None)
            else:
                levels[px]=int(r[7])
            i+=1
        require(bids and asks, f"Need both book sides at {second}")
        bid,ask=max(bids),min(asks)
        expected=(bid,bids[bid],ask,asks[ask])
        require(actual==expected,f'Book differs at {second}: {expected} vs {actual}')
    return len(observed)
