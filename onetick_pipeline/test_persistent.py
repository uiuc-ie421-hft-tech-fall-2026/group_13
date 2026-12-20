import json, tempfile, unittest, sys
from unittest.mock import patch
from pathlib import Path
import build_persistent, persistent as d, feed

class Catalog(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=r=Path(t.name).resolve()
        self.base=r/'db'
        self.base.mkdir()
        (r/'cfg').write_text('DB_LOCATOR.DEFAULT="old"\n')
        for k,v in dict(ROOT=r,BASE=self.base,CONFIG=r/'cfg').items():
            p=patch.object(d,k,v)
            p.start()
            self.addCleanup(p.stop)
    def sample(self,venue,day='20250430'):
        path=self.root/(venue+day)
        path.mkdir()
        t=str(int(d.session.times(day)[1].timestamp())*10**9)
        data={'trd':[[t,t,'1',t,'T','AAPL','1','123.000000','2','BUY']],
              'prl':[[t,t,'2',t,'PRL','AAPL','123.000000','1','R','1','0']]}
        for k,rows in data.items(): feed.write(path/feed.file(k,day),k,rows)
        doc=dict(exchange=venue,backend='OneTick DEFAULT',native_snapshots=300,
                 source=feed.session_audit(data,day,'AAPL',int(d.session.times(day)[0].timestamp())))
        (path/'SUCCESS.json').write_text(json.dumps(doc))
        return path
    def test_publish(self):
        pkg=self.root/'test.pyz'
        build_persistent.build(pkg)
        a,b,c=self.sample('IEX'),self.sample('NASDAQ'),self.sample('IEX','20250501')
        def loader(cmd,**kw):
            files=cmd[cmd.index('-files')+1:]
            if '20250430' in cmd:
                for venue in ('IEX','NASDAQ'):
                    own=[x for x in files if x.name.startswith(venue)]
                    self.assertEqual(len(own),3)
                    for f in own: self.assertIn(venue+'_AAPL',f.read_text())
        with patch.object(sys,'argv',[str(pkg)]),patch.object(d.subprocess,'run',side_effect=loader) as proc,patch.object(d,'verify') as v:
            d.publish([a,b,c])
            ver,parts=d.catalog()
            self.assertEqual(len(parts),2)
            self.assertEqual((ver/'locator.server').read_text().count('<location '),2)
            d.publish([a,b,c])
            self.assertEqual(proc.call_count,2)
            v.side_effect=ValueError('invalid book')
            with self.assertRaises(ValueError): d.publish([self.sample('NASDAQ','20250501')])
            self.assertEqual(d.catalog(),(ver,parts))
    def test_conflict(self):
        row=d.record(self.sample('IEX'))
        with self.assertRaises(ValueError): d.merge({},[row,dict(row,hashes={})])
        row['hashes']={}
        with self.assertRaises(ValueError): d.source(row)
