"""Test untuk penyimpanan raw layer ke Parquet."""

from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from stock_pipeline.storage import (
    add_metadata,
    list_partition_dates,
    partition_path,
    write_parquet_atomic,
)

TRADE_DATE = date(2026, 12, 2)
INGESTED_AT = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)


def make_prices(close: float = 100.0) -> pd.DataFrame:
    """Buat DataFrame harga kecil untuk test."""
    return pd.DataFrame({"symbol": ["BBCA.JK", "BBRI.JK"], "close": [close, close]})


def test_partition_path_uses_hive_style(tmp_path):
    path = partition_path(tmp_path, TRADE_DATE)

    assert path == tmp_path / "date=2026-12-02" / "prices.parquet"


def test_add_metadata_adds_columns_without_mutating_input():
    prices = make_prices()

    result = add_metadata(
        prices, source_name="fake", run_id="run-1", ingested_at=INGESTED_AT
    )

    assert result["source"].tolist() == ["fake", "fake"]
    assert result["run_id"].tolist() == ["run-1", "run-1"]
    assert (result["ingested_at"] == INGESTED_AT).all()
    assert list(prices.columns) == ["symbol", "close"]


def test_write_creates_file_without_leftover_tmp(tmp_path):
    path = partition_path(tmp_path, TRADE_DATE)

    write_parquet_atomic(make_prices(), path)

    assert [p.name for p in path.parent.iterdir()] == ["prices.parquet"]
    assert pd.read_parquet(path)["close"].tolist() == [100.0, 100.0]


def test_write_twice_overwrites_instead_of_appending(tmp_path):
    path = partition_path(tmp_path, TRADE_DATE)

    write_parquet_atomic(make_prices(close=100.0), path)
    write_parquet_atomic(make_prices(close=200.0), path)

    result = pd.read_parquet(path)
    assert len(result) == 2
    assert result["close"].tolist() == [200.0, 200.0]


def fail_after_partial_write(self, path, **kwargs):
    """Tiru penulisan yang mati di tengah jalan."""
    Path(path).write_bytes(b"partial")
    raise OSError("disk full")


def test_failed_write_keeps_old_file_and_removes_tmp(tmp_path):
    path = partition_path(tmp_path, TRADE_DATE)
    write_parquet_atomic(make_prices(close=100.0), path)

    with (
        patch.object(pd.DataFrame, "to_parquet", fail_after_partial_write),
        pytest.raises(OSError, match="disk full"),
    ):
        write_parquet_atomic(make_prices(close=200.0), path)

    assert [p.name for p in path.parent.iterdir()] == ["prices.parquet"]
    assert pd.read_parquet(path)["close"].tolist() == [100.0, 100.0]


def test_list_partition_dates_sorted_and_ignores_other_folders(tmp_path):
    for day in [date(2026, 12, 2), date(2026, 11, 27)]:
        write_parquet_atomic(make_prices(), partition_path(tmp_path, day))
    (tmp_path / "date=2026-12-01").mkdir()

    assert list_partition_dates(tmp_path) == [date(2026, 11, 27), date(2026, 12, 2)]
