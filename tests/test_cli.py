"""Test untuk CLI stock-pipeline."""

import json
from datetime import date
from importlib.metadata import version

import pandas as pd
import pytest

from stock_pipeline.cli import EXIT_FAILURE, EXIT_OK, EXIT_PARTIAL, main
from stock_pipeline.config import load_tickers
from tests.fakes import FakeCalendar, FakeSource


def read_events(capsys) -> list[dict]:
    """Ambil log JSON dari stdout, satu dict per baris."""
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def event_names(events: list[dict]) -> list[str]:
    """Ambil nama event saja, sesuai urutan."""
    return [entry["event"] for entry in events]


def test_version(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])

    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "stock-pipeline" in out
    assert version("stock-pipeline") in out


def test_no_arguments_returns_zero():
    exit_code = main([])

    assert exit_code == EXIT_OK


def test_extract_saves_parquet_and_logs_events(
    fake_source, fake_calendar, capsys, tmp_path
):
    exit_code = main(
        ["extract", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
        source=fake_source,
        calendar=fake_calendar,
    )

    assert exit_code == EXIT_OK
    events = read_events(capsys)
    names = event_names(events)
    assert names[0] == "run_started"
    assert names.count("symbol_fetched") == len(load_tickers())
    assert names[-2:] == ["parquet_saved", "run_finished"]
    assert events[-1]["exit_code"] == EXIT_OK

    run_ids = {entry["run_id"] for entry in events}
    assert len(run_ids) == 1
    assert None not in run_ids

    saved = pd.read_parquet(tmp_path / "date=2026-12-02" / "prices.parquet")
    assert len(saved) == len(load_tickers())
    assert saved["source"].unique().tolist() == ["fake"]
    assert saved["run_id"].unique().tolist() == list(run_ids)


def test_extract_partial_failure_saves_rest_and_exits_three(
    fake_calendar, capsys, tmp_path
):
    source = FakeSource(empty_symbols={"TLKM.JK"})

    exit_code = main(
        ["extract", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
        source=source,
        calendar=fake_calendar,
    )

    assert exit_code == EXIT_PARTIAL
    events = read_events(capsys)
    failed = [entry for entry in events if entry["event"] == "symbol_failed"]
    assert [entry["symbol"] for entry in failed] == ["TLKM.JK"]
    saved_event = next(entry for entry in events if entry["event"] == "parquet_saved")
    assert saved_event["symbols_failed"] == ["TLKM.JK"]

    saved = pd.read_parquet(tmp_path / "date=2026-12-02" / "prices.parquet")
    assert "TLKM.JK" not in saved["symbol"].tolist()
    assert len(saved) == len(load_tickers()) - 1


def test_extract_without_data_returns_one_and_writes_nothing(
    fake_calendar, capsys, tmp_path
):
    source = FakeSource(empty_symbols=set(load_tickers()))

    exit_code = main(
        ["extract", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
        source=source,
        calendar=fake_calendar,
    )

    assert exit_code == EXIT_FAILURE
    events = read_events(capsys)
    assert "no_price_data" in event_names(events)
    assert events[-1]["exit_code"] == EXIT_FAILURE
    assert list(tmp_path.iterdir()) == []


def test_extract_skips_non_trading_day(fake_source, capsys, tmp_path):
    calendar = FakeCalendar(closed_days={date(2026, 11, 29)})

    exit_code = main(
        ["extract", "--date", "2026-11-29", "--data-dir", str(tmp_path)],
        source=fake_source,
        calendar=calendar,
    )

    assert exit_code == EXIT_OK
    names = event_names(read_events(capsys))
    assert names == ["run_started", "non_trading_day_skipped", "run_finished"]
    assert fake_source.calls == []
    assert list(tmp_path.iterdir()) == []


def test_extract_unexpected_error_logs_crash(fake_calendar, capsys, tmp_path):
    source = FakeSource()
    source.fetch_daily_prices = lambda symbol, trade_date: 1 / 0

    with pytest.raises(ZeroDivisionError):
        main(
            ["extract", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
            source=source,
            calendar=fake_calendar,
        )

    events = read_events(capsys)
    assert events[-1]["event"] == "run_crashed"
    assert "ZeroDivisionError" in events[-1]["exception"]


def test_extract_invalid_date_exits_two(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["extract", "--date", "02-12-2026"])

    assert exc_info.value.code == 2
    assert "invalid fromisoformat value" in capsys.readouterr().err
