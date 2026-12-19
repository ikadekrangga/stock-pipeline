"""CLI interface pipeline saham."""

import argparse
import logging
import sys
import time
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from importlib.metadata import version
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from pydantic import ValidationError

from stock_pipeline.config import load_tickers
from stock_pipeline.db import check_connection, connect
from stock_pipeline.extract import extract_prices
from stock_pipeline.load import LoadMismatchError, load_partition
from stock_pipeline.logging_config import configure_logging, run_id_var
from stock_pipeline.runs import (
    STATUS_BY_EXIT_CODE,
    STATUS_CRASHED,
    PostgresRunRecorder,
    RunContext,
    RunRecorder,
)
from stock_pipeline.settings import DatabaseSettings
from stock_pipeline.sources import PriceSource, YFinanceSource
from stock_pipeline.storage import (
    DEFAULT_RAW_DIR,
    add_metadata,
    list_partition_dates,
    partition_path,
    write_parquet_atomic,
)
from stock_pipeline.trading_calendar import (
    TradingCalendar,
    XIDXCalendar,
    trading_days_between,
)
from stock_pipeline.transform import (
    DEFAULT_TRANSFORM_DIR,
    apply_sql_file,
    list_transform_files,
)

logger = logging.getLogger(__name__)

EXCHANGE_TZ = ZoneInfo("Asia/Jakarta")

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2  # dipakai otomatis oleh argparse
EXIT_PARTIAL = 3

LOG_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR"]
MAX_BACKFILL_DAYS = 366
DEFAULT_BACKFILL_DELAY = 1.0


def today_in_jakarta() -> date:
    """Kembalikan tanggal hari ini menurut zona waktu bursa (WIB)."""
    return datetime.now(EXCHANGE_TZ).date()


def build_parser() -> argparse.ArgumentParser:
    """Susun parser argumen beserta semua subcommand."""
    parser = argparse.ArgumentParser(
        prog="stock-pipeline",
        description="Ekstraksi IDX daily harga saham dan memasukkan ke PostgreSQL.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('stock-pipeline')}",
    )
    parser.add_argument(
        "--log-level",
        choices=LOG_LEVELS,
        default="INFO",
        help="Level log minimum (default: INFO).",
    )

    subparsers = parser.add_subparsers(dest="command")

    extract_parser = subparsers.add_parser(
        "extract",
        help="Ambil harga harian semua ticker untuk satu tanggal.",
    )
    extract_parser.add_argument(
        "--date",
        type=date.fromisoformat,
        default=None,
        help="Tanggal perdagangan format YYYY-MM-DD (default: hari ini WIB).",
    )
    extract_parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_RAW_DIR,
        help="Folder raw layer tujuan (default: data/raw).",
    )

    backfill_parser = subparsers.add_parser(
        "backfill",
        help="Ambil harga untuk rentang tanggal (hanya hari bursa).",
    )
    backfill_parser.add_argument(
        "--start",
        type=date.fromisoformat,
        required=True,
        help="Tanggal awal format YYYY-MM-DD (inklusif).",
    )
    backfill_parser.add_argument(
        "--end",
        type=date.fromisoformat,
        required=True,
        help="Tanggal akhir format YYYY-MM-DD (inklusif).",
    )
    backfill_parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_RAW_DIR,
        help="Folder raw layer tujuan (default: data/raw).",
    )
    backfill_parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_BACKFILL_DELAY,
        help="Jeda dalam detik antar tanggal (default: 1.0).",
    )
    backfill_parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Lewati tanggal yang file Parquet-nya sudah ada.",
    )

    load_parser = subparsers.add_parser(
        "load",
        help="Muat file Parquet raw layer ke tabel market.raw_prices.",
    )
    load_target = load_parser.add_mutually_exclusive_group(required=True)
    load_target.add_argument(
        "--date",
        type=date.fromisoformat,
        help="Tanggal perdagangan yang dimuat, format YYYY-MM-DD.",
    )
    load_target.add_argument(
        "--all",
        action="store_true",
        help="Muat semua tanggal yang punya file Parquet di --data-dir.",
    )
    load_parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_RAW_DIR,
        help="Folder raw layer sumber (default: data/raw).",
    )
    transform_parser = subparsers.add_parser(
        "transform",
        help="Jalankan file SQL transform (staging dan mart) sebagai pemilik schema.",
    )
    transform_parser.add_argument(
        "--sql-dir",
        type=Path,
        default=DEFAULT_TRANSFORM_DIR,
        help="Folder file SQL Transform (default: sql/transform).",
    )

    subparsers.add_parser(
        "db-check",
        help="Cek koneksi ke PostgreSQL memakai kredensial dari .env.",
    )
    return parser


def run_command(
    command: str,
    body: Callable[[RunContext], int],
    recorder: RunRecorder,
    **fields: object,
) -> int:
    """Bingkai satu run: run_id, log awal/akhir, durasi, dan catatan pipeline_runs."""
    run = RunContext(run_id=uuid.uuid4().hex)
    token = run_id_var.set(run.run_id)
    started = time.perf_counter()
    logger.info("run_started", extra={"command": command, **fields})
    recorder.start(run.run_id, command, fields, datetime.now(UTC))
    try:
        exit_code = body(run)
    except Exception as exc:
        logger.exception("run_crashed", extra={"duration_ms": _elapsed_ms(started)})
        recorder.finish(
            run.run_id,
            STATUS_CRASHED,
            None,
            run.rows,
            f"{type(exc).__name__}: {exc}"[:1000],
            datetime.now(UTC),
        )
        raise
    else:
        status = STATUS_BY_EXIT_CODE.get(exit_code, "failed")
        logger.info(
            "run_finished",
            extra={
                "exit_code": exit_code,
                "status": status,
                "rows": run.rows,
                "duration_ms": _elapsed_ms(started),
            },
        )
        recorder.finish(
            run.run_id, status, exit_code, run.rows, None, datetime.now(UTC)
        )
        return exit_code
    finally:
        run_id_var.reset(token)


def run_extract(
    trade_date: date,
    source: PriceSource,
    calendar: TradingCalendar,
    data_dir: Path,
    recorder: RunRecorder,
) -> int:
    """Jalankan extract untuk satu tanggal."""
    return run_command(
        "extract",
        lambda run: _extract_and_save(trade_date, source, calendar, data_dir, run),
        recorder,
        trade_date=trade_date,
    )


def run_backfill(
    start: date,
    end: date,
    source: PriceSource,
    calendar: TradingCalendar,
    data_dir: Path,
    delay: float,
    skip_existing: bool,
    recorder: RunRecorder,
) -> int:
    """Jalankan extract untuk setiap hari bursa dalam rentang tanggal."""
    return run_command(
        "backfill",
        lambda run: _backfill(
            start, end, source, calendar, data_dir, delay, skip_existing, run
        ),
        recorder,
        start=start,
        end=end,
    )


def run_db_check(settings: DatabaseSettings | None, recorder: RunRecorder) -> int:
    """Cek apakah kredensial database bisa dipakai untuk terhubung."""
    return run_command("db-check", lambda run: _db_check(settings), recorder)


def _db_check(settings: DatabaseSettings | None) -> int:
    """Isi utama db-check: muat pengaturan, hubungkan, catat hasilnya."""
    settings = settings or _load_db_settings()
    if settings is None:
        return EXIT_FAILURE

    target = {
        "host": settings.host,
        "port": settings.port,
        "database": settings.name,
        "user": settings.user,
    }
    try:
        info = check_connection(settings)
    except psycopg.OperationalError as exc:
        logger.error("db_connection_failed", extra={**target, "error": str(exc)})
        return EXIT_FAILURE

    logger.info("db_connection_ok", extra={**target, **info})
    return EXIT_OK


def run_load(
    trade_date: date | None,
    load_all: bool,
    data_dir: Path,
    calendar: TradingCalendar,
    settings: DatabaseSettings | None,
    recorder: RunRecorder,
) -> int:
    """Muat raw layer ke PostgreSQL untuk satu tanggal atau semua tanggal."""
    return run_command(
        "load",
        lambda run: _load(trade_date, load_all, data_dir, calendar, settings, run),
        recorder,
        trade_date=trade_date,
        load_all=load_all,
    )


def _load(
    trade_date: date | None,
    load_all: bool,
    data_dir: Path,
    calendar: TradingCalendar,
    settings: DatabaseSettings | None,
    run: RunContext,
) -> int:
    """Isi utama load: satu koneksi, satu transaksi per tanggal."""
    if load_all:
        dates = list_partition_dates(data_dir)
    elif not calendar.is_trading_day(trade_date):
        logger.info("non_trading_day_skipped", extra={"trade_date": trade_date})
        return EXIT_OK
    elif not partition_path(data_dir, trade_date).exists():
        logger.error(
            "partition_not_found",
            extra={"path": str(partition_path(data_dir, trade_date))},
        )
        return EXIT_FAILURE
    else:
        dates = [trade_date]

    logger.info("load_planned", extra={"dates": len(dates)})
    if not dates:
        return EXIT_OK

    settings = settings or _load_db_settings()
    if settings is None:
        return EXIT_FAILURE

    exit_codes = []
    total = 0
    try:
        with connect(settings) as conn:
            for day in dates:
                try:
                    with conn.transaction():
                        rows = load_partition(conn, data_dir, day)
                except (psycopg.Error, LoadMismatchError) as exc:
                    logger.error(
                        "partition_load_failed",
                        extra={
                            "trade_date": day,
                            "error_type": type(exc).__name__,
                            "error": str(exc),
                        },
                    )
                    exit_codes.append(EXIT_FAILURE)
                    continue
                total += rows
                run.add_rows(rows)
                exit_codes.append(EXIT_OK)
                logger.info("partition_loaded", extra={"trade_date": day, "rows": rows})
    except psycopg.OperationalError as exc:
        logger.error(
            "db_connection_failed",
            extra={"error_type": type(exc).__name__, "error": str(exc)},
        )
        return EXIT_FAILURE

    logger.info(
        "load_summary",
        extra={
            "dates_ok": exit_codes.count(EXIT_OK),
            "dates_failed": exit_codes.count(EXIT_FAILURE),
            "rows": total,
        },
    )
    return combine_exit_codes(exit_codes)


def run_transform(
    sql_dir: Path, settings: DatabaseSettings | None, recorder: RunRecorder
) -> int:
    """Menjalankan semua file sql transform secara berurutan."""

    return run_command(
        "transform",
        lambda run: _transform(sql_dir, settings),
        recorder,
        sql_dir=sql_dir,
    )


def _transform(sql_dir: Path, settings: DatabaseSettings | None) -> int:
    """Isi utama tahap transform : Satu koneksi pemilik, satu transaksi file."""
    files = list_transform_files(sql_dir)
    logger.info("transform_planned", extra={"files": [path.name for path in files]})
    if not files:
        logger.error("transform_files_not_found", extra={"sql_dir": str(sql_dir)})
        return EXIT_FAILURE

    settings = settings or _load_db_settings()
    if settings is None:
        return EXIT_FAILURE

    owner_settings = settings.as_owner()
    if owner_settings is None:
        logger.error(
            "db_owner_credentials_missing",
            extra={"required": ["DB_OWNER_USER", "DB_OWNER_PASSWORD"]},
        )
        return EXIT_FAILURE

    try:
        with connect(owner_settings) as conn:
            for path in files:
                started = time.perf_counter()
                try:
                    apply_sql_file(conn, path)
                except psycopg.Error as exc:
                    logger.error(
                        "transform_file_failed",
                        extra={
                            "file": path.name,
                            "error_type": type(exc).__name__,
                            "error": str(exc),
                        },
                    )
                    return EXIT_FAILURE
                logger.info(
                    "transform_file_applied",
                    extra={"file": path.name, "duration_ms": _elapsed_ms(started)},
                )
    except psycopg.OperationalError as exc:
        logger.error(
            "db_connection_failed",
            extra={"error_type": type(exc).__name__, "error": str(exc)},
        )
        return EXIT_FAILURE

    logger.info("transform_summary", extra={"files_applied": len(files)})
    return EXIT_OK


def _load_db_settings() -> DatabaseSettings | None:
    """Baca DatabaseSettings; kalau tidak valid, catat field yang salah."""
    try:
        return DatabaseSettings()
    except ValidationError as exc:
        problems = [
            {"field": ".".join(map(str, err["loc"])), "error": err["msg"]}
            for err in exc.errors(include_input=False)
        ]
        logger.error("db_settings_invalid", extra={"problems": problems})
        return None


def _extract_and_save(
    trade_date: date,
    source: PriceSource,
    calendar: TradingCalendar,
    data_dir: Path,
    run: RunContext,
) -> int:
    """Isi utama extract: cek kalender, ambil harga, simpan Parquet."""
    if not calendar.is_trading_day(trade_date):
        logger.info("non_trading_day_skipped", extra={"trade_date": trade_date})
        return EXIT_OK

    symbols = load_tickers()
    result = extract_prices(source, symbols, trade_date)

    if result.prices.empty:
        logger.error("no_price_data", extra={"trade_date": trade_date})
        return EXIT_FAILURE

    raw = add_metadata(
        result.prices,
        source_name=source.name,
        run_id=run.run_id,
        ingested_at=datetime.now(UTC),
    )
    path = partition_path(data_dir, trade_date)
    write_parquet_atomic(raw, path)
    run.add_rows(len(raw))
    logger.info(
        "parquet_saved",
        extra={
            "trade_date": trade_date,
            "path": str(path),
            "rows": len(raw),
            "symbols_ok": len(symbols) - len(result.failed),
            "symbols_failed": sorted(result.failed),
        },
    )

    return EXIT_PARTIAL if result.failed else EXIT_OK


def _backfill(
    start: date,
    end: date,
    source: PriceSource,
    calendar: TradingCalendar,
    data_dir: Path,
    delay: float,
    skip_existing: bool,
    run: RunContext,
) -> int:
    """Isi utama backfill: loop hari bursa dengan jeda antar tanggal."""
    days = trading_days_between(calendar, start, end)
    logger.info("backfill_planned", extra={"trading_days": len(days)})

    exit_codes = []
    fetched_any = False
    for day in days:
        if skip_existing and partition_path(data_dir, day).exists():
            logger.info("date_skipped_existing", extra={"trade_date": day})
            continue
        if fetched_any:
            time.sleep(delay)
        fetched_any = True
        exit_codes.append(_extract_and_save(day, source, calendar, data_dir, run))

    logger.info(
        "backfill_summary",
        extra={
            "dates_ok": exit_codes.count(EXIT_OK),
            "dates_partial": exit_codes.count(EXIT_PARTIAL),
            "dates_failed": exit_codes.count(EXIT_FAILURE),
        },
    )
    return combine_exit_codes(exit_codes)


def combine_exit_codes(exit_codes: list[int]) -> int:
    """Gabungkan exit code per tanggal menjadi satu exit code backfill."""
    if all(code == EXIT_OK for code in exit_codes):
        return EXIT_OK
    if all(code == EXIT_FAILURE for code in exit_codes):
        return EXIT_FAILURE
    return EXIT_PARTIAL


def _elapsed_ms(started: float) -> int:
    """Hitung milidetik sejak `started` (dari time.perf_counter)."""
    return round((time.perf_counter() - started) * 1000)


def _validate_backfill_args(
    parser: argparse.ArgumentParser, args: argparse.Namespace
) -> None:
    """Tolak rentang backfill yang tidak masuk akal (exit code 2)."""
    if args.start > args.end:
        parser.error("--start must be on or before --end")
    if args.end > today_in_jakarta():
        parser.error("--end cannot be in the future")
    if (args.end - args.start).days + 1 > MAX_BACKFILL_DAYS:
        parser.error(f"range is longer than {MAX_BACKFILL_DAYS} days")
    if args.delay < 0:
        parser.error("--delay must be zero or positive")


def default_run_recorder(settings: DatabaseSettings | None) -> RunRecorder:
    """Pencatat run bawaan: tabel market.pipeline_runs di PostgreSQL."""
    return PostgresRunRecorder(settings)


def main(
    argv: list[str] | None = None,
    source: PriceSource | None = None,
    calendar: TradingCalendar | None = None,
    db_settings: DatabaseSettings | None = None,
    run_recorder: RunRecorder | None = None,
) -> int:
    """Titik masuk CLI. Kembalikan exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(args.log_level)
    recorder = run_recorder or default_run_recorder(db_settings)

    if args.command == "extract":
        trade_date = args.date or today_in_jakarta()
        if source is None:
            source = YFinanceSource()
        if calendar is None:
            calendar = XIDXCalendar()
        return run_extract(trade_date, source, calendar, args.data_dir, recorder)

    if args.command == "backfill":
        _validate_backfill_args(parser, args)
        if source is None:
            source = YFinanceSource()
        if calendar is None:
            calendar = XIDXCalendar()
        return run_backfill(
            args.start,
            args.end,
            source,
            calendar,
            args.data_dir,
            args.delay,
            args.skip_existing,
            recorder,
        )

    if args.command == "load":
        if calendar is None and args.date is not None:
            calendar = XIDXCalendar()
        return run_load(
            args.date, args.all, args.data_dir, calendar, db_settings, recorder
        )

    if args.command == "transform":
        return run_transform(args.sql_dir, db_settings, recorder)

    if args.command == "db-check":
        return run_db_check(db_settings, recorder)

    parser.print_help()
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
