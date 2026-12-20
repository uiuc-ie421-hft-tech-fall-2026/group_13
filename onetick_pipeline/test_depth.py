import importlib.util
import random
import sys
import unittest
from decimal import Decimal
from build_session import W3

spec = importlib.util.spec_from_file_location('depth_test_book', W3/'order_book.py')
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class Depth(unittest.TestCase):
    def test_against_full_sort(self):
        rng = random.Random(421)
        book = module.OrderBook({999: 10}, {1001: 20})
        for _ in range(2000):
            px = rng.choice([rng.randrange(950, 1050), Decimal('981.25'), Decimal('981.26')])
            book.apply(rng.randrange(2), px, rng.randrange(10), rng.choice('RRRZ'))
            for ask, side in enumerate([book.bids, book.asks]):
                levels = sorted((p for p in side if side[p] > 0), reverse=not ask)
                self.assertEqual(book.best_ask() if ask else book.best_bid(), levels[0] if levels else None)
                for n in (0, 1, 5, 200):
                    self.assertEqual(book.depth(n, ask), sum(side[p] for p in levels[:n]))
