"""Regression checks for archive input and binary selection. No SDK needed."""
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import iex_week
import session


class BinaryTests(unittest.TestCase):
    def test_stream(self):
        class Pipe(io.BytesIO):
            def close(self):
                self.sent = self.getvalue()
                super().close()
        ts = '1745848800123456789'
        base = [ts, ts, '1', ts, 'T', 'AAPL']
        rows = {'trd':[base+['5','200.25','ABC','@']],
                'prl':[base+['200.25','0','Z','0','1']]}
        pipe = Pipe()
        with tempfile.TemporaryDirectory() as folder, patch('session.subprocess.run'), patch('session.subprocess.Popen') as popen:
            proc = popen.return_value.__enter__.return_value
            proc.stdin = pipe
            proc.wait.return_value = 0
            session.binary_load(Path(folder),rows,'20250428','AAPL','NASDAQ',{})
            self.assertEqual(popen.call_args.args[0][-2:],['-input','-'])
            self.assertFalse((Path(folder)/'ticks.bin').exists())
        self.assertEqual(len(pipe.sent),4*251)
        records = list(struct.iter_unpack(session.WIRE,pipe.sent))
        self.assertEqual([r[0] for r in records],[0,1,2,2])
        self.assertEqual(records[0][1],int(ts))
        self.assertEqual(records[3][9],b'R\0')
        self.assertEqual(records[2][9],b'Z\0')

    def test_binary_request_skips_ascii(self):
        with tempfile.TemporaryDirectory() as folder, patch('iex_week.subprocess.run') as run:
            root = Path(folder)
            path = root/'NASDAQ-20250428-AAPL-test'/'verified-x'
            path.mkdir(parents=True)
            (path/'SUCCESS.json').write_text(json.dumps({'loader':'ascii'}))
            run.return_value.returncode = 1
            with self.assertRaises(RuntimeError):
                iex_week.daily(root,'app',root,'20250428','AAPL','NASDAQ',binary_load=True)
            self.assertIn('--binary-load',run.call_args.args[0])
