"""Streaming readers for the parsed IEX AAPL CSV files."""

from __future__ import annotations

import csv
import heapq
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable, Iterator, TypeVar

from .events import BookUpdateEvent, MarketEvent, Side, TradeEvent


TICK_SIZE = Decimal("0.01")
TRADE_PRICE_UNIT = Decimal("0.0001")

TRADE_COLUMNS = {
    "Packet Capture Time",
    "Send Time",
    "Message ID",
    "Raw Timestamp",
    "Tick Type",
    "Symbol",
    "Size",
    "Price",
    "Trade ID",
    "Sale Condition",
}

BOOK_COLUMNS = {
    "Packet Capture Time",
    "Send Time",
    "Message ID",
    "Raw Timestamp",
    "Tick Type",
    "Symbol",
    "Price",
    "Size",
    "Record Type",
    "Flag",
    "ASK",
}


class CsvDataError(ValueError):
    """Raised when a source row violates the agreed parsed-tick contract."""


def price_to_ticks(raw: str, *, path: Path, row_number: int) -> int:
    """Convert an exact dollar price to integer cents without float drift."""

    try:
        price = Decimal(raw)
    except InvalidOperation as exc:
        raise CsvDataError(f"{path}:{row_number}: invalid Price {raw!r}") from exc
    ticks = price / TICK_SIZE
    if ticks != ticks.to_integral_value():
        raise CsvDataError(
            f"{path}:{row_number}: Price {raw!r} is not aligned to the $0.01 tick"
        )
    if ticks <= 0:
        raise CsvDataError(f"{path}:{row_number}: Price must be positive")
    return int(ticks)


def trade_price_to_units(raw: str, *, path: Path, row_number: int) -> int:
    """Convert a trade price to the parser's exact 1/10,000-dollar unit."""

    try:
        price = Decimal(raw)
    except InvalidOperation as exc:
        raise CsvDataError(f"{path}:{row_number}: invalid Price {raw!r}") from exc
    units = price / TRADE_PRICE_UNIT
    if units != units.to_integral_value() or units <= 0:
        raise CsvDataError(
            f"{path}:{row_number}: trade Price {raw!r} is not a positive 1e-4 value"
        )
    return int(units)


def ticks_to_price(ticks: int) -> str:
    """Format integer cents as a stable two-decimal dollar value."""

    return f"{Decimal(ticks) * TICK_SIZE:.2f}"


def _int_field(row: dict[str, str], name: str, *, path: Path, row_number: int) -> int:
    raw = row.get(name, "")
    try:
        return int(raw)
    except (TypeError, ValueError) as exc:
        raise CsvDataError(f"{path}:{row_number}: invalid {name} {raw!r}") from exc


def _reader(path: Path, required: set[str]) -> tuple[object, csv.DictReader]:
    handle = path.open("r", encoding="utf-8-sig", newline="")
    reader = csv.DictReader(handle)
    actual = set(reader.fieldnames or [])
    missing = required - actual
    if missing:
        handle.close()
        names = ", ".join(sorted(missing))
        raise CsvDataError(f"{path}: missing required columns: {names}")
    return handle, reader


def iter_trades(path: str | Path, *, symbol: str = "AAPL") -> Iterator[TradeEvent]:
    """Yield validated trade rows in source order."""

    source = Path(path)
    handle, reader = _reader(source, TRADE_COLUMNS)
    last_key: tuple[int, int] | None = None
    seen_message_ids: set[int] = set()
    try:
        for row_number, row in enumerate(reader, start=2):
            if row["Tick Type"] != "T":
                raise CsvDataError(
                    f"{source}:{row_number}: expected Tick Type T, got {row['Tick Type']!r}"
                )
            if row["Symbol"] != symbol:
                continue
            timestamp_ns = _int_field(row, "Raw Timestamp", path=source, row_number=row_number)
            message_id = _int_field(row, "Message ID", path=source, row_number=row_number)
            key = (timestamp_ns, message_id)
            if message_id in seen_message_ids:
                raise CsvDataError(
                    f"{source}:{row_number}: duplicate Message ID {message_id}"
                )
            seen_message_ids.add(message_id)
            if last_key is not None and key <= last_key:
                raise CsvDataError(
                    f"{source}:{row_number}: trade rows are not ordered by Raw Timestamp/Message ID"
                )
            last_key = key
            size = _int_field(row, "Size", path=source, row_number=row_number)
            if size <= 0:
                raise CsvDataError(f"{source}:{row_number}: trade Size must be positive")
            yield TradeEvent(
                packet_capture_time_ns=_int_field(
                    row, "Packet Capture Time", path=source, row_number=row_number
                ),
                send_time_ns=_int_field(row, "Send Time", path=source, row_number=row_number),
                message_id=message_id,
                timestamp_ns=timestamp_ns,
                symbol=row["Symbol"],
                row_number=row_number,
                size=size,
                price_1e4=trade_price_to_units(
                    row["Price"], path=source, row_number=row_number
                ),
                trade_id=_int_field(row, "Trade ID", path=source, row_number=row_number),
                sale_condition=row["Sale Condition"],
            )
    finally:
        handle.close()


def iter_book_updates(
    path: str | Path, *, symbol: str = "AAPL"
) -> Iterator[BookUpdateEvent]:
    """Yield validated PRL rows in source order."""

    source = Path(path)
    handle, reader = _reader(source, BOOK_COLUMNS)
    last_key: tuple[int, int] | None = None
    seen_message_ids: set[int] = set()
    try:
        for row_number, row in enumerate(reader, start=2):
            if row["Tick Type"] != "PRL":
                raise CsvDataError(
                    f"{source}:{row_number}: expected Tick Type PRL, got {row['Tick Type']!r}"
                )
            if row["Symbol"] != symbol:
                continue
            timestamp_ns = _int_field(row, "Raw Timestamp", path=source, row_number=row_number)
            message_id = _int_field(row, "Message ID", path=source, row_number=row_number)
            key = (timestamp_ns, message_id)
            if message_id in seen_message_ids:
                raise CsvDataError(
                    f"{source}:{row_number}: duplicate Message ID {message_id}"
                )
            seen_message_ids.add(message_id)
            if last_key is not None and key <= last_key:
                raise CsvDataError(
                    f"{source}:{row_number}: PRL rows are not ordered by Raw Timestamp/Message ID"
                )
            last_key = key
            size = _int_field(row, "Size", path=source, row_number=row_number)
            flag = _int_field(row, "Flag", path=source, row_number=row_number)
            ask = _int_field(row, "ASK", path=source, row_number=row_number)
            if size < 0:
                raise CsvDataError(f"{source}:{row_number}: Size cannot be negative")
            if flag not in (0, 1):
                raise CsvDataError(f"{source}:{row_number}: Flag must be 0 or 1")
            if ask not in (0, 1):
                raise CsvDataError(f"{source}:{row_number}: ASK must be 0 or 1")
            record_type = row["Record Type"]
            if record_type not in {"R", "Z"}:
                raise CsvDataError(
                    f"{source}:{row_number}: Record Type must be R or Z"
                )
            yield BookUpdateEvent(
                packet_capture_time_ns=_int_field(
                    row, "Packet Capture Time", path=source, row_number=row_number
                ),
                send_time_ns=_int_field(row, "Send Time", path=source, row_number=row_number),
                message_id=message_id,
                timestamp_ns=timestamp_ns,
                symbol=row["Symbol"],
                row_number=row_number,
                price_ticks=price_to_ticks(row["Price"], path=source, row_number=row_number),
                size=size,
                record_type=record_type,
                flag=flag,
                side=Side.ASK if ask == 1 else Side.BID,
            )
    finally:
        handle.close()


EventT = TypeVar("EventT", bound=MarketEvent)


def merge_event_streams(*streams: Iterable[EventT]) -> Iterator[EventT]:
    """Merge already ordered streams without loading either CSV into memory."""

    iterators = [iter(stream) for stream in streams]
    heap: list[tuple[tuple[int, int, int], int, EventT]] = []
    seen_message_ids: set[int] = set()
    last_order_key: tuple[int, int] | None = None
    for source_index, iterator in enumerate(iterators):
        try:
            event = next(iterator)
        except StopIteration:
            continue
        heapq.heappush(heap, (event.replay_key, source_index, event))

    while heap:
        _, source_index, event = heapq.heappop(heap)
        order_key = (event.timestamp_ns, event.message_id)
        if event.message_id in seen_message_ids:
            raise CsvDataError(
                f"duplicate Message ID {event.message_id} across merged event streams"
            )
        if last_order_key is not None and order_key <= last_order_key:
            raise CsvDataError("merged event stream is not strictly ordered")
        seen_message_ids.add(event.message_id)
        last_order_key = order_key
        yield event
        try:
            next_event = next(iterators[source_index])
        except StopIteration:
            continue
        heapq.heappush(heap, (next_event.replay_key, source_index, next_event))

