"""Test untuk extract_prices dan retry."""

import logging
from datetime import date

import pytest

from stock_pipeline.extract import MAX_ATTEMPTS, extract_prices
from stock_pipeline.sources import PRICE_COLUMNS
from tests.fakes import FakeSource, FlakySource

TRADE_DATE = date(2026, 12, 2)


def test_extract_combines_all_symbols(fake_source):
    symbols = ["BBCA.JK", "BBRI.JK"]

    result = extract_prices(fake_source, symbols, TRADE_DATE)

    assert list(result.prices.columns) == PRICE_COLUMNS
    assert result.prices["symbol"].tolist() == symbols
    assert result.prices.index.tolist() == [0, 1]
    assert result.failed == {}


def test_extract_calls_source_for_each_symbol(fake_source):
    extract_prices(fake_source, ["BBCA.JK", "BBRI.JK"], TRADE_DATE)

    assert fake_source.calls == [
        ("BBCA.JK", TRADE_DATE),
        ("BBRI.JK", TRADE_DATE),
    ]


def test_extract_records_empty_symbol_as_failed():
    source = FakeSource(empty_symbols={"TLKM.JK"})

    result = extract_prices(source, ["BBCA.JK", "TLKM.JK"], TRADE_DATE)

    assert result.prices["symbol"].tolist() == ["BBCA.JK"]
    assert list(result.failed) == ["TLKM.JK"]


def test_extract_all_empty_returns_empty_frame():
    source = FakeSource(empty_symbols={"BBCA.JK"})

    result = extract_prices(source, ["BBCA.JK"], TRADE_DATE)

    assert result.prices.empty
    assert list(result.prices.columns) == PRICE_COLUMNS
    assert list(result.failed) == ["BBCA.JK"]


def test_extract_retries_transient_error_then_succeeds():
    source = FlakySource(failures=2)

    result = extract_prices(source, ["BBCA.JK"], TRADE_DATE)

    assert len(source.calls) == 3
    assert result.prices["symbol"].tolist() == ["BBCA.JK"]
    assert result.failed == {}


def test_extract_gives_up_after_max_attempts():
    source = FlakySource(failures=100)

    result = extract_prices(source, ["BBCA.JK"], TRADE_DATE)

    assert len(source.calls) == MAX_ATTEMPTS
    assert result.prices.empty
    assert result.failed == {"BBCA.JK": "temporary failure"}


def test_extract_does_not_retry_unexpected_error():
    source = FlakySource(failures=1, error=ValueError("bug"))

    with pytest.raises(ValueError, match="bug"):
        extract_prices(source, ["BBCA.JK"], TRADE_DATE)

    assert len(source.calls) == 1


def test_extract_logs_each_retry(caplog):
    source = FlakySource(failures=2)

    with caplog.at_level(logging.WARNING, logger="stock_pipeline.extract"):
        extract_prices(source, ["BBCA.JK"], TRADE_DATE)

    retries = [r for r in caplog.records if r.getMessage() == "retry_scheduled"]
    assert [r.attempt for r in retries] == [1, 2]
    assert all(r.symbol == "BBCA.JK" for r in retries)
