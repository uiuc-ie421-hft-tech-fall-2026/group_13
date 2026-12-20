"""L2 order book reconstructed from IEX DEEP PRL events.

Each PRL row updates one price level on one side:
  - ASK column: 0 = bid, 1 = ask
  - Record Type: 'R' = set this level to Size, 'Z' = remove this level (size 0)
  - Flag: 0 = partial (more pieces of this atomic update coming), 1 = complete

We keep a price->size map per side. best_bid is the highest bid price with
size > 0; best_ask is the lowest ask price with size > 0.
"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class OrderBook:
    bids: dict[float, int] = field(default_factory=dict)  # price -> size
    asks: dict[float, int] = field(default_factory=dict)

    def apply(self, is_ask: int, price: float, size: int, record_type: str) -> None:
        side = self.asks if is_ask else self.bids
        if record_type == "Z" or size == 0:
            side.pop(price, None)
        else:  # 'R' set/replace
            side[price] = size

    def best_bid(self):
        live = [p for p, s in self.bids.items() if s > 0]
        return max(live) if live else None

    def best_ask(self):
        live = [p for p, s in self.asks.items() if s > 0]
        return min(live) if live else None

    def mid(self):
        b, a = self.best_bid(), self.best_ask()
        if b is None or a is None:
            return None
        return (b + a) / 2.0

    def spread(self):
        b, a = self.best_bid(), self.best_ask()
        if b is None or a is None:
            return None
        return a - b

    def is_crossed(self) -> bool:
        b, a = self.best_bid(), self.best_ask()
        return b is not None and a is not None and b >= a

    def depth(self, n: int, is_ask: bool) -> int:
        """Total displayed size over the n nearest price levels on a side."""
        side = self.asks if is_ask else self.bids
        live = sorted(((p, s) for p, s in side.items() if s > 0),
                      key=lambda x: x[0], reverse=not is_ask)  # bids high->low, asks low->high
        return sum(s for _, s in live[:n])
