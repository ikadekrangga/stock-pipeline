"""Test double untuk sumber harga dan kalender bursa."""

from datetime import date

import pandas as pd

from stock_pipeline.sources import PRICE_COLUMNS, TransientSourceError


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


class FlakySource(FakeSource):
    """Sumber yang gagal sebanyak `failures` kali dulu, baru berhasil."""

    def __init__(self, failures: int, error: Exception | None = None) -> None:
        super().__init__()
        self.failures = failures
        self.error = error or TransientSourceError("temporary failure")

    def fetch_daily_prices(self, symbol: str, trade_date: date) -> pd.DataFrame:
        """Lempar error untuk percobaan awal, lalu kembalikan data contoh."""
        if len(self.calls) < self.failures:
            self.calls.append((symbol, trade_date))
            raise self.error
        return super().fetch_daily_prices(symbol, trade_date)


class FakeCalendar:
    """Kalender palsu: semua hari dianggap buka, kecuali closed_days."""

    def __init__(self, closed_days: set[date] | None = None) -> None:
        self.closed_days = closed_days or set()

    def is_trading_day(self, day: date) -> bool:
        """Kembalikan False hanya untuk tanggal di closed_days."""
        return day not in self.closed_days


class FakeRunRecorder:
    """Pencatat run di memori, untuk memeriksa apa yang dicatat."""

    def __init__(self) -> None:
        self.started: list[dict] = []
        self.finished: list[dict] = []

    def start(self, run_id, command, params, started_at) -> None:
        self.started.append({"run_id": run_id, "command": command, "params": params})

    def finish(self, run_id, status, exit_code, rows, error, finished_at) -> None:
        self.finished.append(
            {
                "run_id": run_id,
                "status": status,
                "exit_code": exit_code,
                "rows": rows,
                "error": error,
            }
        )
