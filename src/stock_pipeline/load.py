"""Load: pindahkan data raw layer (Parquet) ke tabel market.raw_prices."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
import psycopg

from stock_pipeline.sources import PRICE_COLUMNS
from stock_pipeline.storage import partition_path

LOAD_COLUMNS = [*PRICE_COLUMNS, "source", "run_id", "ingested_at"]
PRICE_QUANTUM = Decimal("0.0001")

UPSERT_SQL = """
    INSERT INTO market.raw_prices (
        trade_date, symbol, open, high, low, close, adj_close, volume,
        dividends, stock_splits, source, run_id, ingested_at
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (symbol, trade_date) DO UPDATE SET
        open = EXCLUDED.open,
        high = EXCLUDED.high,
        low = EXCLUDED.low,
        close = EXCLUDED.close,
        adj_close = EXCLUDED.adj_close,
        volume = EXCLUDED.volume,
        dividends = EXCLUDED.dividends,
        stock_splits = EXCLUDED.stock_splits,
        source = EXCLUDED.source,
        run_id = EXCLUDED.run_id,
        ingested_at = EXCLUDED.ingested_at,
        loaded_at = now()
    WHERE (
        raw_prices.open, raw_prices.high, raw_prices.low, raw_prices.close,
        raw_prices.adj_close, raw_prices.volume, raw_prices.dividends,
        raw_prices.stock_splits, raw_prices.source
    ) IS DISTINCT FROM (
        EXCLUDED.open, EXCLUDED.high, EXCLUDED.low, EXCLUDED.close,
        EXCLUDED.adj_close, EXCLUDED.volume, EXCLUDED.dividends,
        EXCLUDED.stock_splits, EXCLUDED.source
    )
"""

COUNT_SQL = "SELECT count(*) FROM market.raw_prices WHERE trade_date = %s"


class LoadMismatchError(Exception):
    """Jumlah baris di database tidak sama dengan jumlah baris di file."""


def read_partition(data_dir: Path, trade_date: date) -> pd.DataFrame:
    """Baca file Parquet satu tanggal, hanya kolom yang dimuat ke database."""
    return pd.read_parquet(partition_path(data_dir, trade_date), columns=LOAD_COLUMNS)


def to_records(df: pd.DataFrame) -> list[tuple]:
    """Ubah DataFrame menjadi tuple bertipe Python, urut sesuai INSERT_SQL."""
    return [to_record(row) for row in df.to_dict("records")]


def to_record(row: dict) -> tuple:
    """Ubah satu baris menjadi tuple yang siap dikirim ke PostgreSQL."""
    return (
        _to_date(row["trade_date"]),
        _to_text(row["symbol"]),
        _to_decimal(row["open"]),
        _to_decimal(row["high"]),
        _to_decimal(row["low"]),
        _to_decimal(row["close"]),
        _to_decimal(row["adj_close"]),
        _to_int(row["volume"]),
        _to_decimal(row["dividends"]),
        _to_decimal(row["stock_splits"]),
        _to_text(row["source"]),
        uuid.UUID(row["run_id"]),
        _to_aware_datetime(row["ingested_at"]),
    )


def load_partition(conn: psycopg.Connection, data_dir: Path, trade_date: date) -> int:
    """Upsert satu tanggal ke raw_prices, lalu cocokkan jumlah barisnya."""
    records = to_records(read_partition(data_dir, trade_date))
    with conn.cursor() as cur:
        cur.executemany(UPSERT_SQL, records)
        cur.execute(COUNT_SQL, (trade_date,))
        (in_db,) = cur.fetchone()
    if in_db != len(records):
        raise LoadMismatchError(
            f"{trade_date}: {len(records)} row(s) in file but {in_db} in database"
        )
    return len(records)


def _to_text(value: object) -> str | None:
    """Teks apa adanya; NaN atau None → None (NULL di database)."""
    if pd.isna(value):
        return None
    return str(value)


def _to_decimal(value: object) -> Decimal | None:
    """float → Decimal dengan 4 digit desimal; NaN atau None → None."""
    if pd.isna(value):
        return None
    return Decimal(repr(float(value))).quantize(PRICE_QUANTUM)


def _to_int(value: object) -> int | None:
    """Angka (termasuk tipe numpy) → int Python; NaN atau None → None."""
    if pd.isna(value):
        return None
    return int(value)


def _to_date(value: object) -> date:
    """date, datetime, atau Timestamp → date."""
    return pd.Timestamp(value).date()


def _to_aware_datetime(value: object) -> datetime:
    """Timestamp ber-zona-waktu → datetime Python; tanpa zona waktu ditolak."""
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        raise ValueError(f"timestamp without time zone: {value!r}")
    return timestamp.to_pydatetime()
