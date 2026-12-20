import csv
import json
import tempfile
from pathlib import Path
from datetime import date
import unittest
from contextlib import redirect_stdout
from io import StringIO
import iex_week


class Weekly(unittest.TestCase):
    def test_partial_then_complete(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            root=Path(tmp)
            app=root/'fake.py'
            app.write_text('raise SystemExit("capture missing")')
            def fixture(d):
                path=root/(d+'-AAPL-job')/'verified-1'
                strategies={}
                for name in iex_week.NAMES:
                    sub=path/'reports'/name
                    sub.mkdir(parents=True)
                    target=name=='profit_target'
                    (sub/'orders.csv').write_text('event,time_et\n'+('TAKE_PROFIT,10:03:00\n' if target else 'HALT,10:10:00\n'))
                    strategies[name]=dict(net_pnl=5.123 if target else -1.111,accounting='PASS',fills=3,costs=0.1,final_inventory=0)
                doc=dict(source=dict(session=d,symbol='AAPL',trades=2,levels=3),
                         strategies=strategies,backend='OneTick DEFAULT',window_et='10:00-11:00',native_snapshots=300)
                (path/'SUCCESS.json').write_text(json.dumps(doc))
            for d in ['20250428','20250429','20250430','20250501']:
                fixture(d)
            self.assertFalse(iex_week.run(root,app,date(2025,4,28),'AAPL'))
            old=next(root.glob('week-*'))
            self.assertFalse(json.loads((old/'summary.json').read_text())['complete'])
            fixture('20250502')
            self.assertTrue(iex_week.run(root,app,date(2025,4,28),'AAPL'))
            new=next(p for p in root.glob('week-*') if p!=old)
            data=json.loads((new/'summary.json').read_text())
            self.assertEqual(data['delta'],'31.170')
            self.assertEqual(data['target_hits'],5)
            with (new/'daily.csv').open() as stream:
                rows=list(csv.DictReader(stream))
            self.assertEqual(rows[-1]['date'],'20250502')
            self.assertTrue(all(r['reused']=='True' for r in rows))
            import shutil
            other=root/'NASDAQ-20250430-AAPL-job'
            shutil.copytree(root/'20250430-AAPL-job',other)
            file=other/'verified-1/SUCCESS.json'
            doc=json.loads(file.read_text())
            doc['exchange']='NASDAQ'
            doc['strategies']['baseline']['net_pnl']=12
            file.write_text(json.dumps(doc))
            pair=iex_week.compare(root,app,'20250430','AAPL')
            self.assertEqual([r['exchange'] for r in pair],['IEX','NASDAQ'])
            self.assertEqual(pair[1]['baseline_net_pnl'],12)
            self.assertNotEqual(pair[0]['result'],pair[1]['result'])
