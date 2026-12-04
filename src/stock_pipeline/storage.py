"""Penyimpanan data mentah ke parquet dengan partisi per tanggal."""

import uuid
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from stock_pipeline.config import PROJECT_ROOT

DEFAULT_RAW_DIR = PROJECT_ROOT / "data" / "raw"
PRICES_FILENAME = "prices.parquet"


def partition_path(base_dir: Path, trade_date: date) -> Path:
    return base_dir / f"date={trade_date.isoformat()}" / PRICES_FILENAME


def add_metadata(
    prices: pd.DataFrame, *, source_name: str, run_id: str, ingested_at: datetime
) -> pd.DataFrame:
    """Menambahkan kolom metadata asal-usul ke salinan DataFrame"""
    df = prices.copy()
    df["ingested_at"] = ingested_at
    df["source"] = source_name
    df["run_id"] = run_id
    return df


def write_parquet_atomic(df: pd.DataFrame, path: Path) -> None:
    """Tulis Parquet atomik: tulis ke file tmp, lalu rename file"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        df.to_parquet(tmp_path, index=False)
        tmp_path.replace(path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def list_partition_dates(base_dir: Path) -> list[date]:
    """Daftar tanggal yang punya file Parquet di raw layer, urut dari terlama."""
    dates = []
    for path in base_dir.glob(f"date=*/{PRICES_FILENAME}"):
        dates.append(date.fromisoformat(path.parent.name.removeprefix("date=")))
    return sorted(dates)
