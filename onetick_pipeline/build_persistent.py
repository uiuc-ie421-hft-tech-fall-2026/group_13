"""Build a standalone zipapp without market data."""
from pathlib import Path
import zipfile
import build_session, vm

def build(path):
    here=Path(__file__).resolve().parent
    loaders=build_session.SERVER/'dataloaders'
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        z.write(here/'persistent.py','__main__.py')
        for name in ('feed','vm','book','session','reports','exchanges','cme_es'):
            z.write(here/(name+'.py'),name+'.py')
        z.write(loaders/'format.cfg','format.cfg')
        z.writestr('generic',vm.schema(loaders))

if __name__=='__main__':
    build(Path(__file__).resolve().parents[1]/'output/market-db.pyz')
