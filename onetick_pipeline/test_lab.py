"""Exercise display-only instrumentation against the actual W3 execution rules."""
import sys
import unittest
import build_session

sys.path.insert(0,str(build_session.W3))
import lab


class Dashboard(unittest.TestCase):
    def test_wide_book(self):
        e=lab.DisplayTarget(0,90_000_000_000,120_000_000_000,lab.Config(),5)
        e.on_prl(0,0,10000,50,'R',0)
        e.on_prl(0,1,10002,50,'R',1)
        e.on_trade(1,1000200,20)
        e.on_prl(2,1,10002,0,'Z',0)
        e.on_prl(2,1,11130,50,'R',1)
        self.assertEqual(e.points[-1][1:],[-.02,-20,-112.62,10000,11130,'trade',100.02])
        self.assertIsNone(e.halt)

    def test_reprice(self):
        # Synthetic long position. A sell fills at the revised limit, not the print.
        e=lab.DisplayTarget(0,90_000_000_000,120_000_000_000,lab.Config(base_size=26),5)
        e.on_prl(0,0,20879,50,'R',0)
        e.on_prl(0,1,20881,50,'R',1)
        e.on_trade(1,2087900,26)
        for t,bid in [(2,20901),(3,20852)]:
            for ask in (0,1):
                e.on_prl(t,ask,e.snap.ask if ask else e.snap.bid,0,'Z',0)
            e.on_prl(t,0,bid,50,'R',0)
            e.on_prl(t,1,bid+2,50,'R',1)
        e.on_trade(7_509_872_650,2090200,26)
        e.advance(e.end)
        lab.check_engine(e,e.cfg)
        audit=e.exit_audit()
        self.assertEqual(audit['quote'],209.01)
        self.assertEqual(audit['avg'],208.52)
        self.assertEqual(audit['impact'],-12.74)
        self.assertEqual(audit['reprices'],1)
        self.assertLess(audit['final'],0)
