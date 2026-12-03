"""Typed market-data events for the lightweight Week 2 harness."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Side(str, Enum):
    """Order-book side used by IEX PRL rows."""

    BID = "BID"
    ASK = "ASK"


@dataclass(frozen=True, slots=True)
class MarketEvent:
    """Fields shared by parsed trade and price-level events."""

    packet_capture_time_ns: int
    send_time_ns: int
    message_id: int
    timestamp_ns: int
    symbol: str
    row_number: int

    @property
    def replay_key(self) -> tuple[int, int, int]:
        """Stable event ordering: exchange time, parser message ID, source row."""

        return (self.timestamp_ns, self.message_id, self.row_number)


@dataclass(frozen=True, slots=True)
class TradeEvent(MarketEvent):
    """One parsed IEX trade report."""

    size: int
    price_1e4: int
    trade_id: int
    sale_condition: str


@dataclass(frozen=True, slots=True)
class BookUpdateEvent(MarketEvent):
    """One IEX price-level replacement or deletion."""

    price_ticks: int
    size: int
    record_type: str
    flag: int
    side: Side

    @property
    def completes_batch(self) -> bool:
        """IEX Flag=1 marks the final PRL row in a logical update batch."""

        return self.flag == 1

