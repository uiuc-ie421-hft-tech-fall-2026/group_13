"""Optional transfer through a user-provided SSH alias, or a Guacamole return ZIP."""
import json
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import zipfile
from feed import file, get, KINDS, require

def exchange(host, out, db, archive):
    require(re.fullmatch(r'(?:[A-Za-z0-9_]+@)?[A-Za-z0-9][A-Za-z0-9._-]*',host),'Supply one SSH alias')
    # No passwords in arguments. Use the user's SSH configuration and known host keys.
    opts=['-o','StrictHostKeyChecking=yes','-o','BatchMode=yes','-o','ConnectTimeout=10']
    ssh=['ssh',*opts,host]
    scp=['scp',*opts]
    root='/student_work/astew24'
    config=root+'/config/one_tick_config.txt'
    prepare=f'umask 077 && test -r {config} && mktemp -d {root}/iex-XXXXXXXX'
    work=subprocess.check_output([*ssh,prepare],text=True).strip()
    require(re.fullmatch(re.escape(root)+r'/iex-[a-zA-Z0-9]{8}',work),'Unexpected SSH working directory')
    print('Private VM work folder',work,flush=True)
    subprocess.run([*scp,out/'fin556.pyz',host+':'+work+'/fin556.pyz'],check=True)
    action=['load','--archive',archive] if archive else ['verify']
    command=shlex.join(['env','TMPDIR='+work,'ONE_TICK_CONFIG='+config,
                        'python3','fin556.pyz',*action,'--db',db,'--context','DEFAULT'])
    subprocess.run([*ssh,'cd '+work+' && '+command],check=True)
    target=out/'verified-iex.zip'
    subprocess.run([*scp,host+':'+work+'/verified-iex.zip',target],check=True)
    return target

def receive(path, reference):
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(path) as z:
        for name in [file(k) for k in KINDS]+['evidence.json']:
            require(z.namelist().count(name)==1 and z.getinfo(name).file_size<16_000_000,
                    'Unexpected or missing VM file '+name)
        for k in KINDS:
            z.extract(file(k),tmp)
        actual=get(Path(tmp))
        evidence=json.loads(z.read('evidence.json'))
        require(evidence['sha256']==reference['sha256'] and evidence['backend']=='OneTick CLI'
                and evidence['native_snapshots'] in (300,301),'VM evidence mismatch')
        return actual,evidence
