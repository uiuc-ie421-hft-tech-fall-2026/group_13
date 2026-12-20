"""Build the portable FIN556 job without market data, binaries or credentials."""
import os
from pathlib import Path
import zipfile
import vm

HERE = Path(__file__).resolve().parent
SERVER = Path(os.environ.get('IE421_REPO', Path.home()/'Documents/group_02_project-fork'))/'server'
W3 = HERE.parent/'AAPL Tape Replay/Competition/w3'


def build(dest, lab=False):
    loaders = SERVER/'dataloaders'
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        if lab:
            z.write(HERE/'lab.py','__main__.py')
            for name in ['iex_week.py','session.py','lab.html']:
                z.write(HERE/name,name)
        else:
            z.write(HERE/'session.py','__main__.py')
        z.write(HERE/'exchanges.py','exchanges.py')
        for name in ('common/mt_common.h','NASDAQ_ITCH/src/nasdaq_parser_mt.cpp','CME/src/cme_parser_mt.cpp'):
            z.write(HERE/'pr37'/name,'pr37/'+name)
        for name in ['vm.py','feed.py','book.py','reports.py']:
            z.write(HERE/name,name)
        for name in ['engine','config','order_book','strategy','profit_target_extension']:
            z.write(W3/(name+'.py'),name+'.py')
        z.writestr('generic',vm.schema(loaders))
        for name in ['format.cfg','example_locator.server']:
            z.write(loaders/name,name)
        for name in ['utils/logger.cpp','utils/logger.h']+[
                'parsers/IEX/src/'+n for n in ('iex_parser_mt.cpp','decode_messages.cpp','decode_messages.h')]:
            data=(SERVER/name).read_text()
            if name.endswith('iex_parser_mt.cpp'):
                # The optional CPU pinning function is Linux-specific.
                data=data.replace('#else\n    cpu_set_t set;', '#elif defined(__APPLE__)\n    return false;\n#else\n    cpu_set_t set;')
            z.writestr(name,data)


if __name__=='__main__':
    out=HERE.parent/'output/iex-session.pyz'
    out.parent.mkdir(exist_ok=True)
    build(out)
    print(out)
    lab_out=out.with_name('iex-lab.pyz')
    build(lab_out,lab=True)
    print(lab_out)
    (out.parent/"market-lab.pyz").write_bytes(lab_out.read_bytes())
