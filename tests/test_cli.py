"""Test untuk CLI stock-pipeline."""

from importlib.metadata import version

import pandas as pd
import pytest

from stock_pipeline.cli import main
from stock_pipeline.config import load_tickers
from tests.fakes import FakeSource


def test_version(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])

    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "stock-pipeline" in out
    assert version("stock-pipeline") in out


def test_no_arguments_returns_zero():
    exit_code = main([])

    assert exit_code == 0


def test_extract_saves_parquet_and_prints_summary(fake_source, capsys, tmp_path):
    exit_code = main(
        ["extract", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
        source=fake_source,
    )

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "Trade date: 2026-12-02" in out
    assert "BBCA.JK: 1 row(s)" in out

    saved = pd.read_parquet(tmp_path / "date=2026-12-02" / "prices.parquet")
    assert len(saved) == len(load_tickers())
    assert saved["source"].unique().tolist() == ["fake"]
    assert saved["run_id"].nunique() == 1


def test_extract_without_data_returns_one_and_writes_nothing(capsys, tmp_path):
    source = FakeSource(empty_symbols=set(load_tickers()))

    exit_code = main(
        ["extract", "--date", "2026-11-29", "--data-dir", str(tmp_path)],
        source=source,
    )

    assert exit_code == 1
    assert "No price data for 2026-11-29" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_extract_invalid_date_exits_two(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["extract", "--date", "02-12-2026"])

    assert exc_info.value.code == 2
    assert "invalid fromisoformat value" in capsys.readouterr().err
