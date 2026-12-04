"""Test untuk konversi data load (tanpa database)."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pandas as pd
import pytest

from stock_pipeline.load import (
    LOAD_COLUMNS,
    UPSERT_SQL,
    read_partition,
    to_record,
    to_records,
)
from stock_pipeline.storage import add_metadata, partition_path, write_parquet_atomic
from tests.fakes import FakeSource

TRADE_DATE = date(2026, 12, 2)
RUN_ID = "3f9a2b7c4d5e6f708192a3b4c5d6e7f8"
INGESTED_AT = datetime(2026, 12, 3, 7, 24, 17, tzinfo=UTC)


def make_row(**overrides) -> dict:
    """Satu baris seperti hasil membaca Parquet raw layer."""
    row = {
        "trade_date": TRADE_DATE,
        "symbol": "BBCA.JK",
        "open": 6075.0,
        "high": 6200.0,
        "low": 6025.0,
        "close": 6175.0,
        "adj_close": 6175.839355,
        "volume": 188730100,
        "dividends": 0.0,
        "stock_splits": 0.0,
        "source": "yfinance",
        "run_id": RUN_ID,
        "ingested_at": pd.Timestamp(INGESTED_AT),
    }
    return {**row, **overrides}


def test_to_record_converts_to_python_types():
    record = to_record(make_row())

    assert record[0] == TRADE_DATE
    assert record[1] == "BBCA.JK"
    assert record[5] == Decimal("6175.0000")
    assert record[6] == Decimal("6175.8394")
    assert record[7] == 188730100
    assert record[11] == uuid.UUID(RUN_ID)
    assert record[12] == INGESTED_AT
    assert len(record) == 13


def test_to_record_turns_missing_values_into_none():
    record = to_record(make_row(open=float("nan"), volume=None))

    assert record[2] is None
    assert record[7] is None


def test_to_record_turns_missing_text_into_none():
    record = to_record(make_row(source=float("nan")))

    assert record[10] is None


def test_to_record_accepts_numpy_numbers():
    numpy_close = pd.Series([6175.0]).iloc[0]
    numpy_volume = pd.Series([5]).iloc[0]

    record = to_record(make_row(close=numpy_close, volume=numpy_volume))

    assert type(record[5]) is Decimal
    assert type(record[7]) is int


def test_to_record_rejects_naive_timestamp():
    with pytest.raises(ValueError, match="without time zone"):
        to_record(make_row(ingested_at=pd.Timestamp("2026-12-03 07:24:17")))


def test_round_trip_from_parquet(tmp_path):
    prices = FakeSource().fetch_daily_prices("BBCA.JK", TRADE_DATE)
    raw = add_metadata(
        prices, source_name="fake", run_id=RUN_ID, ingested_at=INGESTED_AT
    )
    write_parquet_atomic(raw, partition_path(tmp_path, TRADE_DATE))

    records = to_records(read_partition(tmp_path, TRADE_DATE))

    assert len(records) == 1
    assert records[0][0] == TRADE_DATE
    assert records[0][5] == Decimal("105.0000")
    assert records[0][12] == INGESTED_AT


def test_upsert_updates_every_non_key_column():
    assert "ON CONFLICT (symbol, trade_date)" in UPSERT_SQL
    for column in LOAD_COLUMNS:
        if column not in {"symbol", "trade_date"}:
            assert f"{column} = EXCLUDED.{column}" in UPSERT_SQL
