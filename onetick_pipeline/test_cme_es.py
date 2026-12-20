import os, shutil, tempfile, unittest
from pathlib import Path
import cme_es as es
from pr37 import fixtures as f

class TestES(unittest.TestCase):
    def test_rank_shift_and_unknowns(self):
        def level(side,rank,price,action):
            return ['1']*6+[str(price),'5',action,'1',str(side),'4916',str(rank)]
        rows=[level(0,1,5400,'C'),level(1,1,5401,'C'),level(0,2,5399,'C'),
              level(0,1,5400,'D'),level(0,1,5400,'N')]
        self.assertEqual([x[1] for x in es.quotes(rows)],[21600,21600,21596,21600])

    @unittest.skipUnless(shutil.which('tcpdump') and shutil.which('c++'),'requires tcpdump and C++')
    def test_filter_and_parse(self):
        with tempfile.TemporaryDirectory() as name:
            w=Path(name)
            shutil.copytree(Path(__file__).parent/'pr37',w/'pr37')
            (w/'channel.xml').write_text('<connection id="310IA"><ip>224.0.31.1</ip><port>14310</port></connection>')
            t=1746021600000000000
            px=f.px9(546000)
            trade=f.trade48(t,128,[(px,1,4916,1,1,1,0,1),(px,1,123,1,1,1,0,2)])
            book=f.book46(t,128,[(px,2,4916,2,1,1,1,b'0'),(f.px9(546025),1,4916,3,1,1,1,b'1')])
            src=w/'test.pcap'
            f.pcap(src,[(t,f.mdp(1,t,[trade],14311)),(t,f.mdp(1,t,[trade,book])),
                        (t+5000000000,f.mdp(2,t+5000000000,[book]))],True)
            path=es.capture(w,src,os.environ)
            log=es.exchanges.decode(w,[path],es.ID,'CME',os.environ)
            data=es.normalize(w,log)
            self.assertEqual(len(data['trd']),1)
            self.assertEqual(data['trd'][0][7],'5460.000000')
            self.assertEqual(es.simulate(list(es.quotes(data['prl'])),5)['gross_usd'],-12.5)
