"""Publish only generated data, with backup and rollback on copy errors."""
import json
import os
from pathlib import Path
import shutil
import tempfile
from feed import require

def paths():
    names = ['AAPL_IEX_20261103','CanyonTrace','Decoder','stations','Market','Research',
             'Orders','StrategyHour','Competition/Sessions']
    for suffix in ('','Session600/','Session900/','Session3050/','Session3300/'):
        names.extend('Competition/'+suffix+file for file in ('Presentation','Reveal'))
    return {Path(name+'.json') for name in names}

def replace(src, dest):
    dest.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        new=Path(tmp)/dest.name
        shutil.copy2(src,new)
        os.replace(new,dest)

def publish(run, target):
    expected=paths()
    require({p.relative_to(run/'Tape') for p in (run/'Tape').rglob('*.json')}==expected,
            'Incomplete or unexpected Unreal data files')
    changes=[]
    for rel in sorted(expected):
        dest=target/rel
        require(not dest.is_symlink() and dest.resolve().is_relative_to(target.resolve()),'Unsafe target')
        data=json.loads((run/'Tape'/rel).read_text())
        if not dest.exists() or data!=json.loads(dest.read_text()):
            changes.append(rel)
    backup=run/'prior'
    completed=[]
    try:
        for rel in changes:
            dest=target/rel
            if dest.exists():
                replace(dest,backup/rel)
            replace(run/'Tape'/rel,dest)
            completed.append(rel)
    except BaseException:
        for rel in reversed(completed):
            if (backup/rel).exists():
                replace(backup/rel,target/rel)
            else:
                (target/rel).unlink()
        raise
    return [str(p) for p in completed]
