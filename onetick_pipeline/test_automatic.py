import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

from automatic import check_fresh, vm_command, wait_for_export
from handoff import exchange

NAME='iex-0123456789abcdef.zip'

class Automatic(unittest.TestCase):
    def test_transfer(self):
        for mounted in (True, False):
            with self.subTest(mounted=mounted), tempfile.TemporaryDirectory() as d:
                root=Path(d).resolve()
                drive=root/'thinclient_drives/Guacamole/Download'
                if mounted:
                    drive.mkdir(parents=True)
                (root/'fin556-time.pyz').write_text(
                    "import sys, zipfile, os\n"
                    "assert sys.argv[1:]==['verify','--context','DEFAULT']\n"
                    "assert os.environ['ONE_TICK_CONFIG'].endswith('/config/one_tick_config.txt')\n"
                    "with zipfile.ZipFile('verified-iex.zip','x') as z: z.writestr('test','fixture')\n")
                cmd=vm_command(NAME).replace('/student_work/astew24',str(root))
                cmd='id() { printf "onetick\\n"; }\n'+cmd
                subprocess.run(['bash','-c',cmd],env=dict(os.environ,HOME=d),check=True,capture_output=True)
                if mounted:
                    self.assertEqual(wait_for_export(drive/NAME,1),drive/NAME)
                else:
                    self.assertTrue((root/NAME).is_symlink())
                    self.assertTrue(zipfile.is_zipfile(root/NAME))

    def test_no_stale(self):
        with self.assertRaises(ValueError):
            check_fresh({'utc':'2020-01-01T00:00:00+00:00'},time.time())
        check_fresh({'utc':datetime.now(timezone.utc).isoformat()},time.time())
        with self.assertRaises(TimeoutError):
            wait_for_export(Path(NAME),0)
        with self.assertRaises(ValueError):
            vm_command('../other.zip')

    def test_ssh(self):
        with patch('subprocess.check_output',return_value='/student_work/astew24/iex-abc12345\n'),patch('subprocess.run') as run:
            exchange('fin556',Path('test'),'IEX',None)
            command=run.call_args_list[1].args[0][-1]
            self.assertIn('ONE_TICK_CONFIG=/student_work/astew24/config/one_tick_config.txt', command)
            self.assertIn('verify --db IEX --context DEFAULT',command)
            self.assertNotIn(' load ',command)
