"""Logika extract: ambil harga semua simbol untuk satu tanggal, dengan retry."""

import logging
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

logger = logging.getLogger(__name__)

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
            df = fetch_with_retry(source, symbol, trade_date)
        except SourceError as exc:
            failed[symbol] = str(exc)
            logger.error(
                "symbol_failed",
                extra={"symbol": symbol, "trade_date": trade_date, "error": str(exc)},
            )
            continue
        frames.append(df)
        logger.info(
            "symbol_fetched",
            extra={"symbol": symbol, "trade_date": trade_date, "rows": len(df)},
        )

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
        before_sleep=_log_retry,
        reraise=True,
    )
    return retrying(_fetch_once, source=source, symbol=symbol, trade_date=trade_date)


def _fetch_once(source: PriceSource, symbol: str, trade_date: date) -> pd.DataFrame:
    """Satu percobaan ambil data; data kosong dianggap error sementara."""
    df = source.fetch_daily_prices(symbol, trade_date)
    if df.empty:
        raise EmptyDataError(f"{symbol}: no rows for {trade_date}")
    return df


def _log_retry(retry_state: RetryCallState) -> None:
    """Catat percobaan ulang sebagai log WARNING."""
    logger.warning(
        "retry_scheduled",
        extra={
            "symbol": retry_state.kwargs["symbol"],
            "trade_date": retry_state.kwargs["trade_date"],
            "attempt": retry_state.attempt_number,
            "max_attempts": MAX_ATTEMPTS,
            "wait_seconds": round(retry_state.next_action.sleep, 1),
            "error": str(retry_state.outcome.exception()),
        },
    )
