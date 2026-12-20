import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import vm
from feed import get, audit
from run import clip

DATA=Path(os.environ.get('IE421_REPO', Path.home()/'Documents/group_02_project-fork'))/'server/dataloaders/example_data/iex_20261103'

class PipelineTests(unittest.TestCase):
    def test_tape_slice(self):
        raw=get(DATA)
        self.assertEqual(audit(raw)['shares'],1814925)
        for kind,rows in raw.items():
            with (DATA/f'aapl_1000_1005_{kind}.csv').open() as s:
                self.assertEqual(clip(rows,kind),list(csv.reader(s))[1:])
        raw['trd'].pop()
        with self.assertRaises(ValueError):
            audit(raw)

    def test_cli(self):
        for k,fields,values in [('prl','PRICE,SIZE,RECORD_TYPE,EVENT_FLAG,BUY_SELL_FLAG','331.000000,40,R,1,0'),
                                  ('trd','SIZE,PRICE,TRADE_ID,SALE_FLAGS','40,331.000000,25,ODD_LOT')]:
            tick=vm.KINDS[k][0]
            header='TIMESTAMP,CAP_NS,SEND_NS,MESSAGE_ID,RAW_NS,'+fields+',IEX::AAPL,events\n'
            row='1793718000000,1793718000000000001,1793717963000000001,7,1793717963000000000,'+values+',IEX::AAPL,events\n'
            with patch.dict(vm.KINDS,{k:(tick,1)}):
                decoded=vm.decode(header+row,k,'IEX::AAPL')
                self.assertEqual(decoded[0][0],'1793718000000000001')
                self.assertEqual(decoded[0][6:],values.split(','))
                for stamp in ['20261103150000.000000001','20261103150000.000']:
                    self.assertEqual(vm.decode(header+row.replace('1793718000000,',stamp+',',1),k,'IEX::AAPL'),decoded)
                wrong=row.replace('1793718000000,','20261103150000.000000002,',1)
                for bad in [header+wrong,header,header+row*2,header+row.replace('1793718000000,','0,'),
                            header+row.replace('AAPL','IBM'),'DATA_QUALITY_CHANGE:x,MISSING\n'+header+row]:
                    with self.assertRaises(ValueError):
                        vm.decode(bad,k,'IEX::AAPL')

    def test_book_rejects_gap_and_mismatch(self):
        import book
        source = [['0','','','','','','10','2','R','','0'],['1','','','','','','11','4','R','','1']]
        header = 'TIMESTAMP,BID_PRICE1,BID_SIZE1,ASK_PRICE1,ASK_SIZE1,IEX::AAPL,events\n'
        lines = [f'{t}000,10,2,11,4,IEX::AAPL,events\n' for t in range(1793718000,1793718301)]
        self.assertEqual(book.compare(header+''.join(lines),source,'IEX::AAPL'),301)
        with self.assertRaises(ValueError):
            book.compare(header+''.join(lines).replace(',11,4,',',11,7,',1),source,'IEX::AAPL')
        del lines[50]
        with self.assertRaises(ValueError):
            book.compare(header+''.join(lines),source,'IEX::AAPL')

    def test_archive_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/'archive'
            path.mkdir()
            locator=root/'locator.server'
            locator.write_text(f'<db ID="IEX" TICK_TIMESTAMP_TYPE="NANOS"><location access_method="file" location="{path}" start_time="19930101000000" end_time="20501231000000"/></db>')
            vm.check_location(locator,'IEX',path)
            with self.assertRaises(ValueError):
                vm.check_location(locator,'TAQ',path)
            (path/'existing').touch()
            with self.assertRaises(ValueError):
                vm.check_location(locator,'IEX',path)

if __name__=='__main__':
    unittest.main()
