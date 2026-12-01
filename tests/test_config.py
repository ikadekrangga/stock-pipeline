"""Tests for loading the ticker configuration."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from stock_pipeline.config import load_tickers


def write_config(tmp_path: Path, content: str) -> Path:
    """Write a temporary config file and return its path."""
    path = tmp_path / "tickers.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_default_config_is_valid() -> None:
    """The real config/tickers.toml loads without errors."""
    symbols = load_tickers()

    assert len(symbols) >= 1
    assert all(symbol.endswith(".JK") for symbol in symbols)


def test_valid_config_returns_symbols(tmp_path: Path) -> None:
    """A valid file returns the symbols in the same order."""
    # Arrange
    path = write_config(tmp_path, '[tickers]\nsymbols = ["BBCA.JK", "TLKM.JK"]\n')

    # Act
    symbols = load_tickers(path)

    # Assert
    assert symbols == ["BBCA.JK", "TLKM.JK"]


@pytest.mark.parametrize(
    ("content", "expected_message"),
    [
        ('[tickers]\nsymbols = ["BBCA"]\n', "invalid ticker"),
        ('[tickers]\nsymbols = ["bbca.jk"]\n', "invalid ticker"),
        ("[tickers]\nsymbols = []\n", "at least 1"),
        ('[tickers]\nsymbols = ["BBCA.JK", "BBCA.JK"]\n', "duplicate ticker"),
        ('[tickers]\nsimbols = ["BBCA.JK"]\n', "simbols"),
        ("[other]\nkey = 1\n", "tickers"),
    ],
)
def test_invalid_config_raises(
    tmp_path: Path, content: str, expected_message: str
) -> None:
    """Invalid config files are rejected with a clear message."""
    path = write_config(tmp_path, content)

    with pytest.raises(ValidationError, match=expected_message):
        load_tickers(path)
