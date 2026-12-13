"""Exercise the native Python result format without a licensed OneTick instance."""

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


START_UTC = datetime(2026, 11, 3, 15)
END_UTC = datetime(2026, 11, 3, 15, 15)


@pytest.fixture
def validator(monkeypatch):
    pytest.importorskip("pandas")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "src"))
    import validate_iex_trades

    return validate_iex_trades


@pytest.mark.parametrize("timestamp_field", ["Time", "TIMESTAMP"])
def test_native_readback_preserves_nanoseconds_and_trade_id(validator, timestamp_field):
    import numpy as np

    capture_ns = 1793718000123456789
    data = {
        timestamp_field: np.array([capture_ns], dtype="datetime64[ns]"),
        "TRADE_ID": np.array([b"101"]),
        "SIZE": np.array([17]),
        "PRICE": np.array([332.5]),
    }
    result = Mock()
    result.output.return_value = SimpleNamespace(data=data, error=None)
    otq = Mock()
    otq.run.return_value = result

    trades = validator.read_onetick(otq, START_UTC, END_UTC)

    assert trades == [validator.Trade(capture_ns, "101", 17, 332.5)]
    otq.OneTickLib.assert_called_once_with(None)
    otq.Passthrough.return_value.tick_type.assert_called_once_with("T")
    otq.run.assert_called_once_with(
        otq.Graph.return_value,
        symbols="IEX::AAPL",
        start=START_UTC,
        end=END_UTC,
        timezone="UTC",
        time_as_nsec=True,
    )
    result.output.assert_called_once_with("IEX::AAPL")


def test_native_query_surfaces_the_symbol_error(validator):
    otq = Mock()
    otq.run.return_value.output.return_value = SimpleNamespace(data={}, error="Archive unavailable")

    with pytest.raises(RuntimeError, match="IEX::AAPL.*Archive unavailable"):
        validator.run_query(otq, object(), START_UTC, END_UTC)
