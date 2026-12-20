"""Exercise the ZIP protocol with fixture CLI output only, in a disposable directory."""
import csv
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from feed import get, audit
from handoff import receive
import vm

REPO=Path(os.environ.get('IE421_REPO',Path.home()/'Documents/group_02_project-fork'))
LOADERS=REPO/'server/dataloaders'
sys.path.insert(0,str(LOADERS))
import onetick_lite as lite

class Handoff(unittest.TestCase):
    def test_roundtrip(self):
        data=LOADERS/'example_data/iex_20261103'
        raw=get(data)
        reference=audit(raw)
        original=Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.addCleanup(os.chdir,original)
            os.chdir(root)
            app=root/'fin556.pyz'
            vm.bundle(raw,LOADERS,app)
            config=root/'one_tick_config.txt'
            config.touch()
            archive=root/'empty'
            archive.mkdir()
            (root/'locator.server').write_text((LOADERS/'example_locator.server').read_text().replace('/vagrant/OMD/data/iex',str(archive)))
            calls=[]
            def fixture(cmd,cwd,**kwargs):
                calls.append(cmd[0].name)
                if cmd[0].name=='ascii_loader_daily.exe':
                    with (cwd/'book.csv').open() as f:
                        book=list(csv.reader(f))[1:]
                    self.assertEqual(book[0][8],'Z')
                    self.assertEqual(len(book),75547)
                    self.assertEqual(sum(r[8]=='R' and r[7]=='0' for r in book),31603)
                    self.assertTrue(all(r[8]=='R' for r in book[1:]))
                    self.assertIn('type[s] PRL',(cwd/'generic').read_text())
                    return subprocess.CompletedProcess(cmd,0)
                stream=io.StringIO()
                writer=csv.writer(stream)
                chain=(cwd/'chain').read_text()
                suffix=['IEX::AAPL','events']
                if chain.startswith('PASSTHROUGH'):
                    k={'T':'trd','IEX_LEVELS':'prl'}[chain.split(';')[1].split()[0]]
                    fields=['SIZE','PRICE','TRADE_ID','SALE_FLAGS'] if k=='trd' else ['PRICE','SIZE','RECORD_TYPE','EVENT_FLAG','BUY_SELL_FLAG']
                    writer.writerow(['TIMESTAMP','CAP_NS','SEND_NS','MESSAGE_ID','RAW_NS',*fields,*suffix])
                    for row in raw[k]:
                        writer.writerow([int(row[0])//1000000,*row[:4],*row[6:],*suffix])
                else:
                    self.assertIn('OB_SNAPSHOT_FLAT',chain)
                    con=lite.load_day(str(cwd/'20261103_trd.csv'),str(cwd/'20261103_prl.csv'))
                    samples=lite.query_book_snapshots(con,'AAPL',1793718000*10**9,1793718300*10**9)
                    con.close()
                    fields=['BID_PRICE1','BID_SIZE1','ASK_PRICE1','ASK_SIZE1']
                    writer.writerow(['TIMESTAMP',*fields,*suffix])
                    for r in samples:
                        writer.writerow([r['TIMESTAMP']//1000000,*[r[f] for f in fields],*suffix])
                return subprocess.CompletedProcess(cmd,0,stream.getvalue(),'')
            with patch.dict(os.environ,ONE_TICK_CONFIG=str(config)), patch.object(sys,'argv',[str(app),'load','--archive',str(archive)]), patch.object(subprocess,'run',fixture), patch('builtins.print'):
                vm.main()
            self.assertEqual(calls,['ascii_loader_daily.exe']+['tickdb_query.exe']*3)
            result,meta=receive(root/'verified-iex.zip',reference)
            self.assertEqual(result,raw)
            self.assertEqual(meta['native_snapshots'],301)
            os.chdir(original)

if __name__=='__main__':
    unittest.main()
