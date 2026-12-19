"""Test untuk CLI stock-pipeline."""

import json
from datetime import date
from importlib.metadata import version

import pandas as pd
import psycopg
import pytest

from stock_pipeline.cli import (
    EXIT_FAILURE,
    EXIT_OK,
    EXIT_PARTIAL,
    combine_exit_codes,
    main,
)
from stock_pipeline.config import load_tickers
from stock_pipeline.runs import PostgresRunRecorder
from stock_pipeline.settings import DatabaseSettings
from tests.fakes import FakeCalendar, FakeSource

DB_SETTINGS = DatabaseSettings(_env_file=None, user="app", password="s3cret")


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


WEEKEND = {date(2026, 11, 28), date(2026, 11, 29)}


def backfill_args(tmp_path, *extra: str) -> list[str]:
    """Argumen backfill 27–30 Nov 2026 (Jumat sampai Senin) tanpa jeda."""
    return [
        "backfill",
        "--start",
        "2026-11-27",
        "--end",
        "2026-11-30",
        "--data-dir",
        str(tmp_path),
        "--delay",
        "0",
        *extra,
    ]


def test_backfill_processes_only_trading_days(fake_source, capsys, tmp_path):
    calendar = FakeCalendar(closed_days=WEEKEND)

    exit_code = main(backfill_args(tmp_path), source=fake_source, calendar=calendar)

    assert exit_code == EXIT_OK
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "date=2026-11-27",
        "date=2026-11-30",
    ]
    called_dates = {trade_date for _, trade_date in fake_source.calls}
    assert called_dates == {date(2026, 11, 27), date(2026, 11, 30)}

    events = read_events(capsys)
    planned = next(e for e in events if e["event"] == "backfill_planned")
    assert planned["trading_days"] == 2
    assert len({entry["run_id"] for entry in events}) == 1


def test_backfill_skip_existing_only_fetches_missing_dates(
    fake_source, capsys, tmp_path
):
    calendar = FakeCalendar(closed_days=WEEKEND)
    main(
        ["extract", "--date", "2026-11-27", "--data-dir", str(tmp_path)],
        source=FakeSource(),
        calendar=calendar,
    )

    exit_code = main(
        backfill_args(tmp_path, "--skip-existing"),
        source=fake_source,
        calendar=calendar,
    )

    assert exit_code == EXIT_OK
    called_dates = {trade_date for _, trade_date in fake_source.calls}
    assert called_dates == {date(2026, 11, 30)}
    names = event_names(read_events(capsys))
    assert "date_skipped_existing" in names


def test_backfill_partial_when_some_symbols_fail(capsys, tmp_path):
    source = FakeSource(empty_symbols={"TLKM.JK"})
    calendar = FakeCalendar(closed_days=WEEKEND)

    exit_code = main(backfill_args(tmp_path), source=source, calendar=calendar)

    assert exit_code == EXIT_PARTIAL
    summary = next(e for e in read_events(capsys) if e["event"] == "backfill_summary")
    assert summary["dates_partial"] == 2


@pytest.mark.parametrize(
    ("codes", "expected"),
    [
        ([], EXIT_OK),
        ([EXIT_OK, EXIT_OK], EXIT_OK),
        ([EXIT_FAILURE, EXIT_FAILURE], EXIT_FAILURE),
        ([EXIT_OK, EXIT_FAILURE], EXIT_PARTIAL),
        ([EXIT_OK, EXIT_PARTIAL], EXIT_PARTIAL),
    ],
)
def test_combine_exit_codes(codes, expected):
    assert combine_exit_codes(codes) == expected


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        ("2026-11-30", "2026-11-27", "--start must be on or before --end"),
        ("2026-11-27", "2099-01-01", "--end cannot be in the future"),
        ("2024-01-01", "2026-11-30", "range is longer than"),
    ],
)
def test_backfill_rejects_invalid_range(capsys, start, end, message):
    with pytest.raises(SystemExit) as exc_info:
        main(["backfill", "--start", start, "--end", end])

    assert exc_info.value.code == 2
    assert message in capsys.readouterr().err


def test_db_check_logs_ok(monkeypatch, capsys):
    monkeypatch.setattr(
        "stock_pipeline.cli.check_connection",
        lambda settings: {"current_user": "app", "server_version": "18.1"},
    )

    exit_code = main(["db-check"], db_settings=DB_SETTINGS)

    assert exit_code == EXIT_OK
    ok = next(e for e in read_events(capsys) if e["event"] == "db_connection_ok")
    assert ok["server_version"] == "18.1"
    assert ok["user"] == "app"


def test_db_check_failure_exits_one_without_leaking_password(monkeypatch, capsys):
    def refuse(settings):
        raise psycopg.OperationalError("password authentication failed")

    monkeypatch.setattr("stock_pipeline.cli.check_connection", refuse)

    exit_code = main(["db-check"], db_settings=DB_SETTINGS)

    assert exit_code == EXIT_FAILURE
    out = capsys.readouterr().out
    assert "db_connection_failed" in out
    assert "s3cret" not in out


class FakeConnection:
    """Pengganti koneksi psycopg untuk test CLI load."""

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def transaction(self):
        return self


@pytest.fixture
def fake_load(monkeypatch):
    """Ganti koneksi dan load_partition; catat tanggal yang dimuat."""
    loaded: list[date] = []

    def load_partition(conn, data_dir, trade_date):
        loaded.append(trade_date)
        return 5

    monkeypatch.setattr("stock_pipeline.cli.connect", lambda settings: FakeConnection())
    monkeypatch.setattr("stock_pipeline.cli.load_partition", load_partition)
    return loaded


def make_partitions(tmp_path, *days: str) -> None:
    """Buat file Parquet kosong-isi untuk tanggal-tanggal tertentu."""
    for day in days:
        path = tmp_path / f"date={day}" / "prices.parquet"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"")


def test_load_one_date(fake_load, fake_calendar, capsys, tmp_path):
    make_partitions(tmp_path, "2026-12-02")

    exit_code = main(
        ["load", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
        calendar=fake_calendar,
        db_settings=DB_SETTINGS,
    )

    assert exit_code == EXIT_OK
    assert fake_load == [date(2026, 12, 2)]
    summary = next(e for e in read_events(capsys) if e["event"] == "load_summary")
    assert summary["rows"] == 5


def test_load_all_dates_in_order(fake_load, capsys, tmp_path):
    make_partitions(tmp_path, "2026-12-02", "2026-11-27")

    exit_code = main(
        ["load", "--all", "--data-dir", str(tmp_path)], db_settings=DB_SETTINGS
    )

    assert exit_code == EXIT_OK
    assert fake_load == [date(2026, 11, 27), date(2026, 12, 2)]


def test_load_skips_non_trading_day(fake_load, capsys, tmp_path):
    calendar = FakeCalendar(closed_days=WEEKEND)

    exit_code = main(
        ["load", "--date", "2026-11-29", "--data-dir", str(tmp_path)],
        calendar=calendar,
        db_settings=DB_SETTINGS,
    )

    assert exit_code == EXIT_OK
    assert fake_load == []
    assert "non_trading_day_skipped" in event_names(read_events(capsys))


def test_load_missing_partition_exits_one(fake_load, fake_calendar, capsys, tmp_path):
    exit_code = main(
        ["load", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
        calendar=fake_calendar,
        db_settings=DB_SETTINGS,
    )

    assert exit_code == EXIT_FAILURE
    assert fake_load == []
    assert "partition_not_found" in event_names(read_events(capsys))


def test_load_database_error_exits_one(monkeypatch, fake_calendar, capsys, tmp_path):
    make_partitions(tmp_path, "2026-12-02")

    def fail(conn, data_dir, trade_date):
        raise psycopg.errors.UniqueViolation("duplicate key value")

    monkeypatch.setattr("stock_pipeline.cli.connect", lambda settings: FakeConnection())
    monkeypatch.setattr("stock_pipeline.cli.load_partition", fail)

    exit_code = main(
        ["load", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
        calendar=fake_calendar,
        db_settings=DB_SETTINGS,
    )

    assert exit_code == EXIT_FAILURE
    failed = next(
        e for e in read_events(capsys) if e["event"] == "partition_load_failed"
    )
    assert failed["error_type"] == "UniqueViolation"


def test_load_requires_date_or_all(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["load"])

    assert exc_info.value.code == 2
    assert "one of the arguments --date --all is required" in capsys.readouterr().err


def test_load_continues_after_failed_date_and_exits_three(
    monkeypatch, capsys, tmp_path
):
    make_partitions(tmp_path, "2026-11-27", "2026-11-30", "2026-12-01")
    loaded: list[date] = []

    def load_partition(conn, data_dir, trade_date):
        if trade_date == date(2026, 11, 30):
            raise psycopg.errors.NotNullViolation("null value in column")
        loaded.append(trade_date)
        return 5

    monkeypatch.setattr("stock_pipeline.cli.connect", lambda settings: FakeConnection())
    monkeypatch.setattr("stock_pipeline.cli.load_partition", load_partition)

    exit_code = main(
        ["load", "--all", "--data-dir", str(tmp_path)], db_settings=DB_SETTINGS
    )

    assert exit_code == EXIT_PARTIAL
    assert loaded == [date(2026, 11, 27), date(2026, 12, 1)]
    summary = next(e for e in read_events(capsys) if e["event"] == "load_summary")
    assert summary == {**summary, "dates_ok": 2, "dates_failed": 1, "rows": 10}


def test_load_connection_failure_exits_one(monkeypatch, capsys, tmp_path):
    make_partitions(tmp_path, "2026-12-02")

    def refuse(settings):
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setattr("stock_pipeline.cli.connect", refuse)

    exit_code = main(
        ["load", "--all", "--data-dir", str(tmp_path)], db_settings=DB_SETTINGS
    )

    assert exit_code == EXIT_FAILURE
    assert "db_connection_failed" in event_names(read_events(capsys))


def test_run_is_recorded_with_status_and_rows(
    fake_source, fake_calendar, run_recorder, capsys, tmp_path
):
    exit_code = main(
        ["extract", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
        source=fake_source,
        calendar=fake_calendar,
    )

    assert exit_code == EXIT_OK
    [started] = run_recorder.started
    [finished] = run_recorder.finished
    assert started["command"] == "extract"
    assert started["params"] == {"trade_date": date(2026, 12, 2)}
    assert finished == {
        "run_id": started["run_id"],
        "status": "success",
        "exit_code": EXIT_OK,
        "rows": len(load_tickers()),
        "error": None,
    }
    run_ids = {entry["run_id"] for entry in read_events(capsys)}
    assert run_ids == {started["run_id"]}


def test_partial_run_is_recorded_as_partial(fake_calendar, run_recorder, tmp_path):
    source = FakeSource(empty_symbols={"TLKM.JK"})

    main(
        ["extract", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
        source=source,
        calendar=fake_calendar,
    )

    [finished] = run_recorder.finished
    assert finished["status"] == "partial"
    assert finished["exit_code"] == EXIT_PARTIAL
    assert finished["rows"] == len(load_tickers()) - 1


def test_crashed_run_is_recorded_as_crashed(fake_calendar, run_recorder, tmp_path):
    source = FakeSource()
    source.fetch_daily_prices = lambda symbol, trade_date: 1 / 0

    with pytest.raises(ZeroDivisionError):
        main(
            ["extract", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
            source=source,
            calendar=fake_calendar,
        )

    [finished] = run_recorder.finished
    assert finished["status"] == "crashed"
    assert finished["exit_code"] is None
    assert finished["error"].startswith("ZeroDivisionError")


def test_recording_failure_does_not_change_exit_code(
    monkeypatch, fake_source, fake_calendar, capsys, tmp_path
):
    def refuse(settings):
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setattr("stock_pipeline.runs.connect", refuse)

    exit_code = main(
        ["extract", "--date", "2026-12-02", "--data-dir", str(tmp_path)],
        source=fake_source,
        calendar=fake_calendar,
        run_recorder=PostgresRunRecorder(DB_SETTINGS),
    )

    assert exit_code == EXIT_OK
    names = event_names(read_events(capsys))
    assert names.count("run_record_failed") == 1
    assert names[-1] == "run_finished"


OWNER_SETTINGS = DatabaseSettings(
    _env_file=None,
    user="app",
    password="s3cret",
    owner_user="owner",
    owner_password="0wner-s3cret",
)


def make_sql_files(tmp_path, *names: str):
    """Buat file SQL transform kosong-isi di tmp_path."""
    for name in names:
        (tmp_path / name).write_text("SELECT 1;")
    return tmp_path


@pytest.fixture
def fake_transform(monkeypatch):
    """Ganti koneksi dan apply_sql_file; catat user koneksi dan file yang dijalankan."""
    calls: dict[str, list] = {"users": [], "files": []}

    def connect(settings):
        calls["users"].append(settings.user)
        return FakeConnection()

    def apply_sql_file(conn, path):
        calls["files"].append(path.name)

    monkeypatch.setattr("stock_pipeline.cli.connect", connect)
    monkeypatch.setattr("stock_pipeline.cli.apply_sql_file", apply_sql_file)
    return calls


def test_transform_runs_files_in_order_as_owner(
    fake_transform, run_recorder, capsys, tmp_path
):
    sql_dir = make_sql_files(tmp_path, "02_b.sql", "01_a.sql")

    exit_code = main(
        ["transform", "--sql-dir", str(sql_dir)], db_settings=OWNER_SETTINGS
    )

    assert exit_code == EXIT_OK
    assert fake_transform["users"] == ["owner"]
    assert fake_transform["files"] == ["01_a.sql", "02_b.sql"]
    summary = next(e for e in read_events(capsys) if e["event"] == "transform_summary")
    assert summary["files_applied"] == 2
    assert run_recorder.started[0]["command"] == "transform"
    assert run_recorder.finished[0]["status"] == "success"


def test_transform_stops_at_first_failed_file(monkeypatch, capsys, tmp_path):
    sql_dir = make_sql_files(tmp_path, "01_a.sql", "02_b.sql", "03_c.sql")
    applied: list[str] = []

    def apply_sql_file(conn, path):
        if path.name == "02_b.sql":
            raise psycopg.errors.SyntaxError('syntax error at or near "FROM"')
        applied.append(path.name)

    monkeypatch.setattr("stock_pipeline.cli.connect", lambda settings: FakeConnection())
    monkeypatch.setattr("stock_pipeline.cli.apply_sql_file", apply_sql_file)

    exit_code = main(
        ["transform", "--sql-dir", str(sql_dir)], db_settings=OWNER_SETTINGS
    )

    assert exit_code == EXIT_FAILURE
    assert applied == ["01_a.sql"]
    failed = next(
        e for e in read_events(capsys) if e["event"] == "transform_file_failed"
    )
    assert failed["file"] == "02_b.sql"
    assert failed["error_type"] == "SyntaxError"


def test_transform_without_owner_credentials_exits_one(
    fake_transform, capsys, tmp_path
):
    sql_dir = make_sql_files(tmp_path, "01_a.sql")
    no_owner = DatabaseSettings(
        _env_file=None,
        user="app",
        password="s3cret",
        owner_user=None,
        owner_password=None,
    )

    exit_code = main(["transform", "--sql-dir", str(sql_dir)], db_settings=no_owner)

    assert exit_code == EXIT_FAILURE
    assert fake_transform["users"] == []
    assert "db_owner_credentials_missing" in event_names(read_events(capsys))


def test_transform_without_sql_files_exits_one(fake_transform, capsys, tmp_path):
    exit_code = main(
        ["transform", "--sql-dir", str(tmp_path)], db_settings=OWNER_SETTINGS
    )

    assert exit_code == EXIT_FAILURE
    assert fake_transform["users"] == []
    assert "transform_files_not_found" in event_names(read_events(capsys))


def test_transform_does_not_log_owner_password(fake_transform, capsys, tmp_path):
    sql_dir = make_sql_files(tmp_path, "01_a.sql")

    main(["transform", "--sql-dir", str(sql_dir)], db_settings=OWNER_SETTINGS)

    assert "0wner-s3cret" not in capsys.readouterr().out
