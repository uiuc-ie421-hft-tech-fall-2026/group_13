"""PR 37 compressed capture integration, with fixture OneTick executables."""
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

from pr37 import fixtures as f
import build_session
import exchanges
import iex_week
from test_session import CLI


def compress(path):
    if not shutil.which('zstd'):
        return path
    subprocess.run(['zstd','-q',path],check=True)
    return Path(str(path)+'.zst')


def nasdaq(path):
    start=1746021600*10**9
    offset=36000*10**9
    packets=[
        (-1,[f.R(1,'AAPL',offset-3),f.A(1,10,b'B',50,1000000,'AAPL',offset-2),
             f.A(1,11,b'S',50,1000200,'AAPL',offset-1)]),
        (0,[f.A(1,20,b'B',7,1234,'AAPL',offset),f.A(1,21,b'B',8,1235,'AAPL',offset),
            f.D(1,20,offset)]),
        (1,[f.U(1,10,12,50,1000000,offset+1)]),
        (301*10**9,[f.E(1,11,10,1,offset+301*10**9),f.C(1,11,1,2,b'N',1000200,offset+301*10**9+1)]),
        (3601*10**9,[f.D(1,12,offset+3601*10**9)])]
    seq=1
    records=[]
    for ns,msgs in packets:
        records.append((start+ns,f.frame(f.mold('TESTABCDEF',seq,msgs))))
        seq+=len(msgs)
    f.pcap(path,records,nsec=True)
    return compress(path)


class Venues(unittest.TestCase):
    def test_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            for hh in range(16):
                for mm in range(0,60,10):
                    (d/f'ny4-xnas-tvitch-a-20250430T{hh:02}{mm:02}00.pcap.zst').touch()
            paths=exchanges.files_for_day(d,'20250430')
            self.assertEqual(len(paths),49)
            self.assertIn('T070000',paths[0].name)
            self.assertIn('T150000',paths[-1].name)
            paths[-2].unlink()
            with self.assertRaises(ValueError):
                exchanges.files_for_day(d,'20250430')

    def test_venues(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp).resolve()
            build_session.build(d/'real.pyz',lab=True)
            (d/'bin').mkdir()
            for exe in ['ascii_loader_daily.exe','tickdb_query.exe']:
                path=d/'bin'/exe
                path.write_text(CLI.replace('IEX::','NASDAQ::').replace("    Path('archive/marker').touch", """    assert args[args.index('-dbname')+1]=='NASDAQ'
    assert 'ID="NASDAQ"' in Path('locator.server').read_text()
    assert 'type NASDAQ_LEVELS =' in Path('generic').read_text()
    Path('archive/marker').touch"""))
                path.chmod(0o700)
            (d/'license.dat').touch()
            (d/'config.txt').write_text('DB_LOCATOR.DEFAULT="unused"\n')
            with zipfile.ZipFile(d/'real.pyz') as z,zipfile.ZipFile(d/'app.pyz','w') as out:
                for name in z.namelist():
                    data=z.read(name)
                    if name=='session.py':
                        data+=b'\nROOT=OT=Path(sys.argv[0]).resolve().parent\nCONFIG=ROOT/"config.txt"\n'
                    out.writestr(name,data)
            def run(*args):
                subprocess.run([sys.executable,'app.pyz',*args],cwd=d,check=True)
            p=nasdaq(d/'nas.pcap')
            run('20250430','AAPL','--exchange','NASDAQ','--pcap',p)
            job=next(d.glob('NASDAQ-20250430-AAPL-*'))
            result=next(job.glob('verified-*'))
            info=iex_week.read_result(result,'20250430','AAPL','NASDAQ')
            self.assertEqual(info['trades'],1)
            self.assertEqual(info['levels'],10)
            with self.assertRaises(ValueError):
                iex_week.read_result(result,'20250430','AAPL','IEX')
            self.assertEqual(json.loads((job/'loaded.json').read_text())['native']['non_printable_excluded'],1)
            run('20250430','AAPL','--exchange','NASDAQ','--resume',job)
            f.cme_capture(d)
            bad=subprocess.run([sys.executable,'app.pyz','20250214','1001','--exchange','CME',
                                '--pcap',compress(d/'cme.pcap')],cwd=d,capture_output=True,text=True)
            self.assertNotEqual(bad.returncode,0)
            self.assertIn('missing packets',bad.stderr)
            ts=f.T_CME
            msgs=[f.definition(54,224,'ESH5',1001),
                  f.book46(ts,128,[(f.px9(6000.25),10,1001,1,3,1,0,b'0')]),
                  f.trade48(ts,129,[(f.px9(6000.25),2,1001,2,1,1,0,77)])]
            f.pcap(d/'clean.pcap',[(ts,f.mdp(1,ts,msgs))],True)
            run('20250214','1001','--exchange','CME','--pcap',compress(d/'clean.pcap'))
            self.assertIn('ESH5',next(d.glob('CME-*/native_prl.csv')).read_text())
