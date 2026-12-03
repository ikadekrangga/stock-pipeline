"""Test untuk adapter YFinanceSource dengan yfinance di-mock."""

from datetime import date
from unittest.mock import patch

import pandas as pd

from stock_pipeline.sources import PRICE_COLUMNS, YFinanceSource

TRADE_DATE = date(2026, 12, 2)


def make_yfinance_frame() -> pd.DataFrame:
    """Tiru bentuk DataFrame hasil yfinance history(auto_adjust=False)."""
    index = pd.DatetimeIndex(
        [pd.Timestamp("2026-12-02", tz="Asia/Jakarta")],
        name="Date",
    )
    return pd.DataFrame(
        {
            "Open": [6075.0],
            "High": [6200.0],
            "Low": [6025.0],
            "Close": [6175.0],
            "Adj Close": [6175.0],
            "Volume": [188730100],
            "Dividends": [0.0],
            "Stock Splits": [0.0],
        },
        index=index,
    )


@patch("stock_pipeline.sources.yf.Ticker")
def test_fetch_normalizes_to_standard_schema(mock_ticker):
    mock_ticker.return_value.history.return_value = make_yfinance_frame()

    result = YFinanceSource().fetch_daily_prices("BBCA.JK", TRADE_DATE)

    assert list(result.columns) == PRICE_COLUMNS
    row = result.iloc[0]
    assert row["trade_date"] == TRADE_DATE
    assert row["symbol"] == "BBCA.JK"
    assert row["close"] == 6175.0


@patch("stock_pipeline.sources.yf.Ticker")
def test_fetch_calls_yfinance_with_expected_arguments(mock_ticker):
    mock_ticker.return_value.history.return_value = make_yfinance_frame()

    YFinanceSource(timeout=5.0).fetch_daily_prices("BBCA.JK", TRADE_DATE)

    mock_ticker.assert_called_once_with("BBCA.JK")
    mock_ticker.return_value.history.assert_called_once_with(
        start=TRADE_DATE,
        end=date(2026, 12, 3),
        auto_adjust=False,
        timeout=5.0,
    )


@patch("stock_pipeline.sources.yf.Ticker")
def test_fetch_empty_returns_empty_frame(mock_ticker):
    mock_ticker.return_value.history.return_value = pd.DataFrame()

    result = YFinanceSource().fetch_daily_prices("BBCA.JK", TRADE_DATE)

    assert result.empty
    assert list(result.columns) == PRICE_COLUMNS
