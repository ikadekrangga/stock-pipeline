"""Testing Command untuk CLI"""

from importlib.metadata import version

import pytest

from stock_pipeline.cli import main
from stock_pipeline.config import load_tickers
from tests.fakes import FakeSource


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    """--version print version package yang terinstall dan keluar dengan code 0"""
    # Arrange
    expected_version = version("stock-pipeline")

    # Act
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])

    # Assert
    assert exc_info.value.code == 0
    output = capsys.readouterr().out
    assert "stock-pipeline" in output
    assert expected_version in output


def test_no_arguments_returns_zero() -> None:
    """Run tanpa argument command akan mengembalikan nilai 0"""
    # Act
    exit_code = main([])

    # Assert
    assert exit_code == 0


def test_extract_prints_summary(fake_source, capsys):
    exit_code = main(["extract", "--date", "2026-12-02"], source=fake_source)

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "Trade date: 2026-12-02" in out
    assert "BBCA.JK: 1 row(s)" in out


def test_extract_without_data_returns_one(capsys):
    source = FakeSource(empty_symbols=set(load_tickers()))

    exit_code = main(["extract", "--date", "2026-11-29"], source=source)

    assert exit_code == 1
    assert "No price data for 2026-11-29" in capsys.readouterr().err


def test_extract_invalid_date_exits_two(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["extract", "--date", "02-12-2026"])

    assert exc_info.value.code == 2
    assert "invalid fromisoformat value" in capsys.readouterr().err
