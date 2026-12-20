"""Exercise the actual zipapp and team parser. Only the two OneTick tools are fixtures."""
import gzip
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import build_session
import session


def capture(path):
    with gzip.open(path,'wb') as out:
        out.write(struct.pack('<IHHIIII',0xa1b2c3d4,2,4,0,0,65535,1))
        for seq,second in enumerate([1746021598,1746021640,1746025300]):
            ts=(second-37)*10**9
            def message(code,symbol,price):
                row=struct.pack('<cBq8sIq',code,int(code!=b'T'),ts,symbol.ljust(8),50,price)
                return row+struct.pack('<q',seq+1) if code==b'T' else row
            messages=[message(b'8',b'AAPL',1000000),message(b'5',b'AAPL',1000200),
                      message(b'T',b'AAPL',1000100),message(b'T',b'MSFT',1000100)]
            body=b''.join(struct.pack('<H',len(m))+m for m in messages)
            frame=bytes(42)+struct.pack('<BBHIIHHqqq',1,0,0x8004,1,42,len(body),4,0,1+seq*4,ts)+body
            out.write(struct.pack('<IIII',second,0,len(frame),len(frame))+frame)


CLI="""#!/usr/bin/env python3
import csv,os,sys
from pathlib import Path
args=sys.argv
cfg=Path(os.environ['ONE_TICK_CONFIG'])
assert str(Path('locator.server').resolve()) in cfg.read_text()
assert str(Path('archive').resolve()) in Path('locator.server').read_text()
if 'loader' in args[0]:
    assert args[args.index('-datadate')+1]=='20250430'
    Path('archive/marker').touch(exist_ok=False)
else:
    assert Path('archive/marker').exists()
    assert Path('symbols').read_text().strip()=='IEX::AAPL'
    chain=Path('chain').read_text()
    suffix=['IEX::AAPL','events']
    w=csv.writer(sys.stdout)
    if chain.startswith('PASSTHROUGH'):
        assert '20250430000000' in args and '20250501000000' in args
        trade=';T ' in chain
        fields='SIZE PRICE TRADE_ID SALE_FLAGS' if trade else 'PRICE SIZE RECORD_TYPE EVENT_FLAG BUY_SELL_FLAG'
        w.writerow(['TIMESTAMP','CAP_NS','SEND_NS','MESSAGE_ID','RAW_NS',*fields.split(),*suffix])
        for r in list(csv.reader(open('20250430_'+('trd' if trade else 'prl')+'.csv')))[1:]:
            w.writerow([int(r[0])//1000000,*r[:4],*r[6:],*suffix])
    else:
        assert '20250430140000' in args and '20250430140500' in args
        w.writerow(['TIMESTAMP','BID_PRICE1','BID_SIZE1','ASK_PRICE1','ASK_SIZE1',*suffix])
        for t in range(1746021600,1746021900):
            w.writerow([t*1000,100,50,'100.02',50,*suffix])
"""


class Session(unittest.TestCase):
    def test_april(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            build_session.build(root/'real.pyz')
            (root/'bin').mkdir()
            for exe in ['ascii_loader_daily.exe','tickdb_query.exe']:
                f=root/'bin'/exe
                f.write_text(CLI)
                f.chmod(0o700)
            (root/'license.dat').touch()
            (root/'config.txt').write_text('DB_LOCATOR.DEFAULT="unused"\n')
            with zipfile.ZipFile(root/'real.pyz') as z, zipfile.ZipFile(root/'test.pyz','w') as app:
                for n in z.namelist():
                    data=z.read(n)
                    if n=='__main__.py':
                        data=data.replace(b'    main()\n',b'    ROOT=OT=Path.cwd()\n    CONFIG=ROOT/"config.txt"\n    main()\n')
                    app.writestr(n,data)
            capture(root/'sample.pcap.gz')
            cmd=[sys.executable,'test.pyz','2025-04-30','aapl','--pcap','sample.pcap.gz']
            subprocess.run(cmd,cwd=root,check=True)
            job=next(root.glob('20250430-AAPL-*'))
            result=json.loads(next(job.glob('verified-*/SUCCESS.json')).read_text())
            self.assertEqual(result['source']['trades'],3)
            self.assertEqual(result['native_snapshots'],300)
            self.assertEqual(len(result['strategies']),2)
            subprocess.run(cmd+['--resume',str(job)],cwd=root,check=True)

    def test_other_symbol(self):
        self.assertEqual(session.times('20261103')[1].hour,15)
        self.assertEqual(session.times('20250430')[1].hour,14)
        self.assertEqual(next(session.book.normalize([['2000000','','','','','MSFT']]))[5],'MSFT')
