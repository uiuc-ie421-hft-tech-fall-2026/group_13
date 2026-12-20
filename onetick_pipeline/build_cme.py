"""Package the CME adapter with the same OneTick resources as market-lab."""
import sys, zipfile, xml.etree.ElementTree as ET
from pathlib import Path
import build_session, vm

here=Path(__file__).resolve().parent
cfg=ET.parse(sys.argv[1] if len(sys.argv)>1 else Path.home()/'Downloads/config.xml').getroot()
ch=cfg.find("./channel[@id='310']")
assert ch.find("./products/product[@code='ES']") is not None
con=ch.find("./connections/connection[@id='310IA']")
assert con.findtext('type')=='Incremental' and con.findtext('feed')=='A'
out=here.parent/'output/cme-es310.pyz'
loaders=build_session.SERVER/'dataloaders'
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
    z.write(here/'cme_es.py','__main__.py')
    z.write(here/'cme_replay.html','replay.html')
    z.writestr('channel.xml',ET.tostring(con))
    for name in ['session.py','feed.py','book.py','vm.py','reports.py','exchanges.py',
                 'pr37/common/mt_common.h','pr37/CME/src/cme_parser_mt.cpp']:
        z.write(here/name,name)
    for name in ['format.cfg','example_locator.server']:
        z.write(loaders/name,name)
    z.writestr('generic',vm.schema(loaders))
print(out)
