"""Sumber data harga saham dan skema kolom standar pipeline."""

from datetime import date, timedelta
from typing import Protocol

import pandas as pd
import yfinance as yf

PRICE_COLUMNS = [
    "trade_date",
    "symbol",
    "open",
    "high",
    "low",
    "close",
    "adj_close",
    "volume",
    "dividends",
    "stock_splits",
]

YFINANCE_COLUMN_MAP = {
    "Date": "trade_date",
    "Open": "open",
    "High": "high",
    "Low": "low",
    "Close": "close",
    "Adj Close": "adj_close",
    "Volume": "volume",
    "Dividends": "dividends",
    "Stock Splits": "stock_splits",
}


class PriceSource(Protocol):
    """Kontrak untuk semua sumber harga harian"""

    name: str

    def fetch_daily_prices(self, symbol: str, trade_date: date) -> pd.DataFrame:
        """Mengambil harga tiap simbol pada satu tanggal sesuai PRICE_COLUMNS"""
        ...


class YFinanceSource:
    """Adapter pembungkus yfinance ke skema standar pipeline"""

    name = "yfinance"

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    def fetch_daily_prices(self, symbol: str, trade_date: date) -> pd.DataFrame:
        """Mengambil daily data raw dari Yahoo Finance"""
        raw = yf.Ticker(symbol).history(
            start=trade_date,
            end=trade_date + timedelta(days=1),
            auto_adjust=False,
            timeout=self.timeout,
        )

        if raw.empty:
            return pd.DataFrame(columns=PRICE_COLUMNS)
        return _normalize(raw, symbol)


def _normalize(raw: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Mengubah Dataframe mentah yfinance ke skema PRICE_COLUMNS"""
    df = raw.reset_index().rename(columns=YFINANCE_COLUMN_MAP)
    df["trade_date"] = df["trade_date"].dt.date
    df["symbol"] = symbol
    return df[PRICE_COLUMNS]
