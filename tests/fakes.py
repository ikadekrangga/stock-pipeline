"""Test double untuk sumber harga."""

from datetime import date

import pandas as pd

from stock_pipeline.sources import PRICE_COLUMNS


class FakeSource:
    """Sumber harga palsu yang tidak memakai internet."""

    name = "fake"

    def __init__(self, empty_symbols: set[str] | None = None) -> None:
        self.empty_symbols = empty_symbols or set()
        self.calls: list[tuple[str, date]] = []

    def fetch_daily_prices(self, symbol: str, trade_date: date) -> pd.DataFrame:
        """Kembalikan satu baris data contoh, atau frame kosong."""
        self.calls.append((symbol, trade_date))
        if symbol in self.empty_symbols:
            return pd.DataFrame(columns=PRICE_COLUMNS)

        row = {
            "trade_date": trade_date,
            "symbol": symbol,
            "open": 100.0,
            "high": 110.0,
            "low": 90.0,
            "close": 105.0,
            "adj_close": 105.0,
            "volume": 1000,
            "dividends": 0.0,
            "stock_splits": 0.0,
        }
        return pd.DataFrame([row], columns=PRICE_COLUMNS)
