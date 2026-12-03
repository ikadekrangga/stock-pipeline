"""CLI interface pipeline saham."""

import argparse
import logging
import sys
import time
import uuid
from datetime import UTC, date, datetime
from importlib.metadata import version
from pathlib import Path
from zoneinfo import ZoneInfo

from stock_pipeline.config import load_tickers
from stock_pipeline.extract import extract_prices
from stock_pipeline.logging_config import configure_logging, run_id_var
from stock_pipeline.sources import PriceSource, YFinanceSource
from stock_pipeline.storage import (
    DEFAULT_RAW_DIR,
    add_metadata,
    partition_path,
    write_parquet_atomic,
)
from stock_pipeline.trading_calendar import TradingCalendar, XIDXCalendar

logger = logging.getLogger(__name__)

EXCHANGE_TZ = ZoneInfo("Asia/Jakarta")

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2  # dipakai otomatis oleh argparse
EXIT_PARTIAL = 3

LOG_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR"]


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
    return parser


def run_extract(
    trade_date: date,
    source: PriceSource,
    calendar: TradingCalendar,
    data_dir: Path,
) -> int:
    """Jalankan satu run extract dengan run_id, catat awal dan akhirnya."""
    run_id = uuid.uuid4().hex
    token = run_id_var.set(run_id)
    started = time.perf_counter()
    logger.info("run_started", extra={"command": "extract", "trade_date": trade_date})
    try:
        exit_code = _extract_and_save(trade_date, source, calendar, data_dir, run_id)
        logger.info(
            "run_finished",
            extra={"exit_code": exit_code, "duration_ms": _elapsed_ms(started)},
        )
        return exit_code
    except Exception:
        logger.exception("run_crashed", extra={"duration_ms": _elapsed_ms(started)})
        raise
    finally:
        run_id_var.reset(token)


def _extract_and_save(
    trade_date: date,
    source: PriceSource,
    calendar: TradingCalendar,
    data_dir: Path,
    run_id: str,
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
        run_id=run_id,
        ingested_at=datetime.now(UTC),
    )
    path = partition_path(data_dir, trade_date)
    write_parquet_atomic(raw, path)
    logger.info(
        "parquet_saved",
        extra={
            "path": str(path),
            "rows": len(raw),
            "symbols_ok": len(symbols) - len(result.failed),
            "symbols_failed": sorted(result.failed),
        },
    )

    return EXIT_PARTIAL if result.failed else EXIT_OK


def _elapsed_ms(started: float) -> int:
    """Hitung milidetik sejak `started` (dari time.perf_counter)."""
    return round((time.perf_counter() - started) * 1000)


def main(
    argv: list[str] | None = None,
    source: PriceSource | None = None,
    calendar: TradingCalendar | None = None,
) -> int:
    """Titik masuk CLI. Kembalikan exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(args.log_level)

    if args.command == "extract":
        trade_date = args.date or today_in_jakarta()
        if source is None:
            source = YFinanceSource()
        if calendar is None:
            calendar = XIDXCalendar()
        return run_extract(trade_date, source, calendar, args.data_dir)

    parser.print_help()
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
