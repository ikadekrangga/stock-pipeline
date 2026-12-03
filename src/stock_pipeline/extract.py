"""Logika extract: ambil harga semua simbol untuk satu tanggal, dengan retry."""

import sys
from dataclasses import dataclass, field
from datetime import date

import pandas as pd
from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from stock_pipeline.sources import (
    PRICE_COLUMNS,
    EmptyDataError,
    PriceSource,
    SourceError,
    TransientSourceError,
)

MAX_ATTEMPTS = 4
RETRY_WAIT = wait_exponential_jitter(initial=1, max=30, jitter=1)


@dataclass
class ExtractResult:
    """Hasil extract: harga yang berhasil dan simbol yang gagal."""

    prices: pd.DataFrame
    failed: dict[str, str] = field(default_factory=dict)


def extract_prices(
    source: PriceSource, symbols: list[str], trade_date: date
) -> ExtractResult:
    """Ambil harga semua simbol; simbol yang tetap gagal dicatat di failed."""
    frames = []
    failed = {}
    for symbol in symbols:
        try:
            frames.append(fetch_with_retry(source, symbol, trade_date))
        except SourceError as exc:
            failed[symbol] = str(exc)

    if not frames:
        return ExtractResult(prices=pd.DataFrame(columns=PRICE_COLUMNS), failed=failed)
    return ExtractResult(prices=pd.concat(frames, ignore_index=True), failed=failed)


def fetch_with_retry(
    source: PriceSource, symbol: str, trade_date: date
) -> pd.DataFrame:
    """Ambil satu simbol, coba ulang dengan backoff untuk error sementara."""
    retrying = Retrying(
        retry=retry_if_exception_type(TransientSourceError),
        stop=stop_after_attempt(MAX_ATTEMPTS),
        wait=RETRY_WAIT,
        before_sleep=_report_retry,
        reraise=True,
    )
    return retrying(_fetch_once, source, symbol, trade_date)


def _fetch_once(source: PriceSource, symbol: str, trade_date: date) -> pd.DataFrame:
    """Satu percobaan ambil data; data kosong dianggap error sementara."""
    df = source.fetch_daily_prices(symbol, trade_date)
    if df.empty:
        raise EmptyDataError(f"{symbol}: no rows for {trade_date}")
    return df


def _report_retry(retry_state: RetryCallState) -> None:
    """Cetak info percobaan ulang ke stderr."""
    exc = retry_state.outcome.exception()
    wait = retry_state.next_action.sleep
    print(
        f"Attempt {retry_state.attempt_number}/{MAX_ATTEMPTS} failed ({exc}); "
        f"retrying in {wait:.1f}s",
        file=sys.stderr,
    )
