"""Sumber data harga saham dan skema kolom standar pipeline."""

from datetime import date, timedelta
from typing import Protocol

import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFException, YFPricesMissingError, YFRateLimitError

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

TRANSIENT_ERRORS = (OSError, YFRateLimitError)


class SourceError(Exception):
    """Kegagalan mengambil data dari sumber."""


class TransientSourceError(SourceError):
    """Kegagalan sementara yang layak dicoba ulang."""


class EmptyDataError(TransientSourceError):
    """Sumber tidak mengembalikan baris pada hari bursa."""


class PriceSource(Protocol):
    """Kontrak untuk semua sumber harga harian."""

    name: str

    def fetch_daily_prices(self, symbol: str, trade_date: date) -> pd.DataFrame:
        """Ambil harga satu simbol pada satu tanggal dalam skema PRICE_COLUMNS."""
        ...


class YFinanceSource:
    """Adapter yang membungkus yfinance ke skema standar pipeline."""

    name = "yfinance"

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout
        # Default yfinance menelan error jaringan lalu mengembalikan frame kosong.
        # Matikan supaya error asli sampai ke sini dan bisa diklasifikasikan.
        yf.config.debug.hide_exceptions = False

    def fetch_daily_prices(self, symbol: str, trade_date: date) -> pd.DataFrame:
        """Ambil harga harian mentah (tidak disesuaikan) dari Yahoo Finance."""
        try:
            raw = yf.Ticker(symbol).history(
                start=trade_date,
                end=trade_date + timedelta(days=1),
                auto_adjust=False,
                timeout=self.timeout,
            )
        except YFPricesMissingError:
            return pd.DataFrame(columns=PRICE_COLUMNS)
        except TRANSIENT_ERRORS as exc:
            raise TransientSourceError(f"{symbol}: {exc}") from exc
        except YFException as exc:
            raise SourceError(f"{symbol}: {exc}") from exc

        if raw.empty:
            return pd.DataFrame(columns=PRICE_COLUMNS)
        return _normalize(raw, symbol)


def _normalize(raw: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Ubah DataFrame mentah yfinance ke skema PRICE_COLUMNS."""
    df = raw.reset_index().rename(columns=YFINANCE_COLUMN_MAP)
    df["trade_date"] = df["trade_date"].dt.date
    df["symbol"] = symbol
    return df[PRICE_COLUMNS]
