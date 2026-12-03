"""Test untuk extract_prices."""

from datetime import date

from stock_pipeline.extract import extract_prices
from stock_pipeline.sources import PRICE_COLUMNS
from tests.fakes import FakeSource

TRADE_DATE = date(2026, 12, 2)


def test_extract_combines_all_symbols(fake_source):
    symbols = ["BBCA.JK", "BBRI.JK"]

    result = extract_prices(fake_source, symbols, TRADE_DATE)

    assert list(result.columns) == PRICE_COLUMNS
    assert result["symbol"].tolist() == symbols
    assert result.index.tolist() == [0, 1]


def test_extract_calls_source_for_each_symbol(fake_source):
    extract_prices(fake_source, ["BBCA.JK", "BBRI.JK"], TRADE_DATE)

    assert fake_source.calls == [
        ("BBCA.JK", TRADE_DATE),
        ("BBRI.JK", TRADE_DATE),
    ]


def test_extract_skips_empty_symbols():
    source = FakeSource(empty_symbols={"TLKM.JK"})

    result = extract_prices(source, ["BBCA.JK", "TLKM.JK"], TRADE_DATE)

    assert result["symbol"].tolist() == ["BBCA.JK"]


def test_extract_all_empty_returns_empty_frame():
    source = FakeSource(empty_symbols={"BBCA.JK"})

    result = extract_prices(source, ["BBCA.JK"], TRADE_DATE)

    assert result.empty
    assert list(result.columns) == PRICE_COLUMNS
