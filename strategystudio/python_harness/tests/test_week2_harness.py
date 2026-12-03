from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from week2_harness.events import BookUpdateEvent, Side, TradeEvent
from week2_harness.feed import CsvDataError, iter_trades, merge_event_streams
from week2_harness.order_book import validate_book_updates
from week2_harness.runner import run_replay
from week2_harness.strategy import StrategyConfig, StrategyMode, Week1Strategy


FIXTURES = Path(__file__).parent / "fixtures"


def book_event(
    message_id: int,
    timestamp_ns: int,
    *,
    side: Side,
    price_ticks: int,
    size: int,
    flag: int,
) -> BookUpdateEvent:
    return BookUpdateEvent(
        packet_capture_time_ns=timestamp_ns,
        send_time_ns=timestamp_ns,
        message_id=message_id,
        timestamp_ns=timestamp_ns,
        symbol="AAPL",
        row_number=message_id + 1,
        price_ticks=price_ticks,
        size=size,
        record_type="Z" if size == 0 else "R",
        flag=flag,
        side=side,
    )


def trade_event(message_id: int, timestamp_ns: int) -> TradeEvent:
    return TradeEvent(
        packet_capture_time_ns=timestamp_ns,
        send_time_ns=timestamp_ns,
        message_id=message_id,
        timestamp_ns=timestamp_ns,
        symbol="AAPL",
        row_number=message_id + 1,
        size=10,
        price_1e4=1_010_050,
        trade_id=message_id,
        sale_condition="REGULAR_HOURS|ODD_LOT",
    )


class FeedTests(unittest.TestCase):
    def test_trade_reader_preserves_half_cent_price(self) -> None:
        event = next(iter_trades(FIXTURES / "trd.csv"))
        self.assertEqual(event.price_1e4, 1_000_050)

    def test_stream_merge_uses_timestamp_then_message_id(self) -> None:
        trades = [trade_event(3, 10), trade_event(5, 20)]
        books = [
            book_event(2, 10, side=Side.BID, price_ticks=100, size=10, flag=1),
            book_event(4, 20, side=Side.ASK, price_ticks=102, size=10, flag=1),
        ]
        self.assertEqual(
            [event.message_id for event in merge_event_streams(trades, books)],
            [2, 3, 4, 5],
        )

    def test_stream_merge_rejects_duplicate_message_id_across_sources(self) -> None:
        trades = [trade_event(2, 10)]
        books = [
            book_event(2, 10, side=Side.BID, price_ticks=100, size=10, flag=1)
        ]
        with self.assertRaises(CsvDataError):
            list(merge_event_streams(trades, books))


class OrderBookValidationTests(unittest.TestCase):
    def test_empty_stream_is_incomplete(self) -> None:
        report, anomalies = validate_book_updates([], source="memory")
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(anomalies, [])

    def test_crossed_intermediate_row_is_not_sampled_before_flag_one(self) -> None:
        events = [
            book_event(1, 1, side=Side.BID, price_ticks=100, size=10, flag=0),
            book_event(2, 1, side=Side.ASK, price_ticks=102, size=10, flag=1),
            book_event(3, 2, side=Side.BID, price_ticks=103, size=10, flag=0),
            book_event(4, 2, side=Side.BID, price_ticks=103, size=0, flag=1),
        ]
        report, anomalies = validate_book_updates(events, source="memory")
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["counts"]["logical_events"], 2)
        self.assertNotIn("crossed_event_states", report["counts"])
        self.assertEqual(anomalies, [])

    def test_crossed_completed_batch_fails(self) -> None:
        events = [
            book_event(1, 1, side=Side.BID, price_ticks=103, size=10, flag=0),
            book_event(2, 1, side=Side.ASK, price_ticks=102, size=10, flag=1),
        ]
        report, anomalies = validate_book_updates(events, source="memory")
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["counts"]["crossed_event_states"], 1)
        self.assertEqual(anomalies[0]["type"], "crossed_book")


class StrategyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = StrategyConfig(
            mode=StrategyMode.FULL,
            trading_start_ns=0,
            shutdown_start_ns=10_000_000_000,
            session_end_ns=11_000_000_000,
        )

    def _seed_quote(self, strategy: Week1Strategy) -> list:
        strategy.on_book_update(
            book_event(1, 1, side=Side.BID, price_ticks=10_000, size=100, flag=0)
        )
        return strategy.on_book_update(
            book_event(2, 1, side=Side.ASK, price_ticks=10_002, size=100, flag=1)
        )

    def test_balanced_book_generates_passive_two_sided_quote(self) -> None:
        strategy = Week1Strategy(self.config)
        intents = self._seed_quote(strategy)
        self.assertEqual(len(intents), 1)
        quote = intents[0]
        self.assertEqual(quote.action, "QUOTE")
        self.assertEqual(quote.bid_price_ticks, 10_000)
        self.assertEqual(quote.ask_price_ticks, 10_002)
        self.assertEqual((quote.bid_size, quote.ask_size), (20, 20))

    def test_filled_inventory_limit_removes_risk_increasing_side(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        intents = strategy.on_fill(
            fill_id="fill-1",
            side=Side.BID,
            quantity=100,
            price_ticks=10_000,
            timestamp_ns=2,
        )
        self.assertEqual(strategy.inventory, 100)
        self.assertEqual(len(intents), 1)
        self.assertEqual(intents[0].bid_size, 0)
        self.assertEqual(intents[0].ask_size, 20)

    def test_fill_forces_fresh_intent_even_if_rounded_prices_do_not_move(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        intents = strategy.on_fill(
            fill_id="fill-1",
            side=Side.BID,
            quantity=1,
            price_ticks=10_000,
            timestamp_ns=2,
        )
        self.assertEqual(len(intents), 1)
        self.assertEqual(intents[0].reason, "inventory_changed_after_fill")

    def test_stale_fill_cancels_still_working_quote_state(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        intents = strategy.on_fill(
            fill_id="fill-1",
            side=Side.BID,
            quantity=1,
            price_ticks=10_000,
            timestamp_ns=1_100_000_002,
        )
        self.assertEqual([intent.action for intent in intents], ["CANCEL_ALL"])
        self.assertEqual(intents[0].reason, "stale_book")

    def test_shutdown_fill_cancels_quotes_before_flattening(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        intents = strategy.on_fill(
            fill_id="fill-1",
            side=Side.BID,
            quantity=20,
            price_ticks=10_000,
            timestamp_ns=self.config.shutdown_start_ns,
        )
        self.assertEqual(
            [intent.action for intent in intents], ["CANCEL_ALL", "FLATTEN"]
        )

    def test_duplicate_fill_id_does_not_change_inventory_twice(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        strategy.on_fill(
            fill_id="fill-1",
            side=Side.BID,
            quantity=20,
            price_ticks=10_000,
            timestamp_ns=2,
        )
        strategy.on_fill(
            fill_id="fill-1",
            side=Side.BID,
            quantity=20,
            price_ticks=10_000,
            timestamp_ns=3,
        )
        self.assertEqual(strategy.inventory, 20)
        self.assertEqual(strategy.stats["duplicate_fills_ignored"], 1)

    def test_trade_cancels_quotes_when_book_is_stale(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        intents = strategy.on_trade(trade_event(3, 1_100_000_002))
        self.assertEqual(len(intents), 1)
        self.assertEqual(intents[0].action, "CANCEL_ALL")
        self.assertEqual(intents[0].reason, "stale_book")

    def test_trade_does_not_evaluate_an_open_prl_batch(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        strategy.on_book_update(
            book_event(3, 2, side=Side.BID, price_ticks=10_003, size=10, flag=0)
        )
        self.assertEqual(strategy.on_trade(trade_event(4, 2)), [])
        self.assertIsNotNone(strategy.current_quote)

    def test_timer_cancels_stale_quote_without_a_market_event(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        intents = strategy.on_timer(1_000_000_002)
        self.assertEqual(intents[0].action, "CANCEL_ALL")
        self.assertEqual(intents[0].reason, "stale_book")

    def test_shutdown_requests_flatten_for_residual_inventory(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        strategy.on_fill(
            fill_id="fill-1",
            side=Side.BID,
            quantity=20,
            price_ticks=10_000,
            timestamp_ns=2,
        )
        intents = strategy.on_timer(self.config.shutdown_start_ns)
        flatten = [intent for intent in intents if intent.action == "FLATTEN"]
        self.assertEqual(len(flatten), 1)
        self.assertEqual(flatten[0].flatten_side, "SELL")
        self.assertEqual(flatten[0].flatten_size, 20)
        self.assertEqual(flatten[0].flatten_limit_price_ticks, 10_000)

    def test_late_fill_after_flatten_generates_new_flatten_intent(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        strategy.on_fill(
            fill_id="opening-fill",
            side=Side.BID,
            quantity=20,
            price_ticks=10_000,
            timestamp_ns=2,
        )
        strategy.on_timer(self.config.shutdown_start_ns)
        strategy.on_fill(
            fill_id="flatten-fill",
            side=Side.ASK,
            quantity=20,
            price_ticks=10_000,
            timestamp_ns=self.config.shutdown_start_ns + 1,
        )
        intents = strategy.on_fill(
            fill_id="late-old-bid-fill",
            side=Side.BID,
            quantity=10,
            price_ticks=10_000,
            timestamp_ns=self.config.shutdown_start_ns + 2,
        )
        flatten = [intent for intent in intents if intent.action == "FLATTEN"]
        self.assertEqual(len(flatten), 1)
        self.assertEqual(flatten[0].flatten_size, 10)

    def test_flatten_rejection_reissues_current_residual(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        strategy.on_fill(
            fill_id="fill-1",
            side=Side.BID,
            quantity=20,
            price_ticks=10_000,
            timestamp_ns=2,
        )
        strategy.on_timer(self.config.shutdown_start_ns)
        intents = strategy.on_flatten_rejected(
            timestamp_ns=self.config.shutdown_start_ns + 1
        )
        self.assertEqual([intent.action for intent in intents], ["FLATTEN"])
        self.assertEqual(intents[0].flatten_size, 20)

    def test_loss_limit_halts_later_requoting(self) -> None:
        strategy = Week1Strategy(self.config)
        self._seed_quote(strategy)
        cancel = strategy.on_pnl(
            realized=Decimal("-25"), unrealized=Decimal("0"), timestamp_ns=2
        )
        self.assertEqual(cancel[0].reason, "session_loss_limit")
        later = strategy.on_book_update(
            book_event(4, 3, side=Side.BID, price_ticks=10_000, size=101, flag=1)
        )
        self.assertEqual(later, [])
        self.assertEqual(strategy.halt_reason, "session_loss_limit")


class ReplayTests(unittest.TestCase):
    def test_end_to_end_calls_both_handlers(self) -> None:
        config = StrategyConfig(
            trading_start_ns=0,
            shutdown_start_ns=3,
            session_end_ns=100,
        )
        summary = run_replay(
            trades_path=FIXTURES / "trd.csv",
            book_path=FIXTURES / "prl.csv",
            config=config,
        )
        self.assertEqual(summary["status"], "PASS")
        self.assertEqual(summary["counts"]["trade_events"], 1)
        self.assertEqual(summary["counts"]["book_rows"], 2)
        self.assertGreaterEqual(summary["counts"]["quote_intents"], 1)

    def test_wrong_symbol_cannot_false_pass(self) -> None:
        config = StrategyConfig(
            symbol="MSFT",
            trading_start_ns=0,
            shutdown_start_ns=3,
            session_end_ns=100,
        )
        summary = run_replay(
            trades_path=FIXTURES / "trd.csv",
            book_path=FIXTURES / "prl.csv",
            config=config,
        )
        self.assertEqual(summary["status"], "INCOMPLETE")
        self.assertEqual(summary["counts"]["merged_events"], 0)


if __name__ == "__main__":
    unittest.main()

