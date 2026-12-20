"""OneTick replay using a saved export, a fresh Guacamole transfer, or SSH."""
import argparse
from datetime import datetime, timezone
import re
from pathlib import Path
import secrets
import subprocess
import sys
import time
import zipfile
from feed import audit, get, require
from handoff import receive

ROOT = Path(__file__).resolve().parent.parent
DOWNLOADS = Path.home() / 'Downloads'
DATA = Path.home() / 'Documents/group_02_project-fork/server/dataloaders/example_data/iex_20261103'
SAVED = ROOT / 'output' / 'verified-iex-20261103.zip'

def vm_command(name):
    # Name contains a locally generated hex nonce, never user input.
    require(re.fullmatch(r'iex-[0-9a-f]{16}\.zip', name), 'Invalid export name')
    return f"""(
set -eu
umask 077
cd /student_work/astew24
export ONE_TICK_CONFIG="$PWD/config/one_tick_config.txt"
export TMPDIR="$PWD"
job=$(mktemp -d "$PWD/replay-XXXXXXXX")
cd "$job"
if id -Gn | tr ' ' '\\n' | grep -qx onetick
then
    python3 ../fin556-time.pyz verify --context DEFAULT
else
    sg onetick -c 'python3 ../fin556-time.pyz verify --context DEFAULT'
fi
dest="$HOME/thinclient_drives/Guacamole/Download"
if [ -d "$dest" ] && [ -w "$dest" ] && cp -n verified-iex.zip "$dest/{name}"
then
    printf 'Download requested. Check your Mac Downloads folder.\\n'
else
    ln -s "$job/verified-iex.zip" "$HOME/{name}"
    printf 'Double-click {name} in the Guacamole file browser.\\n'
fi
printf 'Verified file saved in %s\\n' "$job"
)"""

def wait_for_export(path, timeout=900):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file() and not path.is_symlink() and zipfile.is_zipfile(path):
            return path
        time.sleep(1)
    raise TimeoutError(f'No completed download at {path}. No data installed.')

def check_fresh(meta, started):
    timestamp=datetime.fromisoformat(meta['utc'])
    now=datetime.now(timezone.utc).timestamp()
    require(timestamp.tzinfo is not None and started-120 <= timestamp.timestamp() <= now+120,
            'The export predates this refresh or the VM clock is out of sync.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    modes=p.add_mutually_exclusive_group()
    modes.add_argument('--saved',action='store_true')
    modes.add_argument('--ssh',help='Approved FIN556 SSH alias')
    p.add_argument('--pcap',type=Path)
    args=p.parse_args()
    cmd=[sys.executable,'-B','-u',str(ROOT/'pipeline/run.py'),'--install']
    if args.pcap:
        cmd.extend(['--pcap',str(args.pcap)])
    if args.ssh is not None:
        cmd.extend(['--ssh',args.ssh])
    else:
        if args.saved:
            path=SAVED
            print('Replaying the saved November 3, 2026 OneTick export. No VM connection.')
        else:
            started=time.time()
            name='iex-'+secrets.token_hex(8)+'.zip'
            path=DOWNLOADS/name
            require(not path.exists(),'Unexpected existing export')
            command=vm_command(name)
            print('Paste the following block into your FIN556 terminal and press Return.\n')
            print(command)
            if sys.platform=='darwin' and subprocess.run(['pbcopy'],input=command,text=True).returncode==0:
                print('\nCopied to your clipboard.')
            print('Waiting up to 15 minutes for',path,flush=True)
            wait_for_export(path)
        source=get(DATA)
        events,meta=receive(path,audit(source))
        require(events==source and meta.get('symbol_query')=='IEX::AAPL' and meta.get('context')=='DEFAULT',
                'Expected the FIN556 private IEX::AAPL archive')
        if not args.saved:
            check_fresh(meta, started)
        del source,events
        print('OneTick verification UTC',meta['utc'],'| Native snapshots',meta['native_snapshots'],flush=True)
        cmd.extend(['--return-zip',str(path)])
    subprocess.run(cmd,cwd=ROOT,check=True)

if __name__=='__main__':
    main()
