"""CLI interface pipeline saham."""

import argparse
import sys
import uuid
from datetime import UTC, date, datetime
from importlib.metadata import version
from pathlib import Path
from zoneinfo import ZoneInfo

from stock_pipeline.config import load_tickers
from stock_pipeline.extract import extract_prices
from stock_pipeline.sources import PriceSource, YFinanceSource
from stock_pipeline.storage import (
    DEFAULT_RAW_DIR,
    add_metadata,
    partition_path,
    write_parquet_atomic,
)
from stock_pipeline.trading_calendar import TradingCalendar, XIDXCalendar

EXCHANGE_TZ = ZoneInfo("Asia/Jakarta")

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2  # dipakai otomatis oleh argparse
EXIT_PARTIAL = 3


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
    """Jalankan extract untuk satu tanggal dan simpan hasilnya ke raw layer."""
    if not calendar.is_trading_day(trade_date):
        print(f"{trade_date} is not an IDX trading day, skipping")
        return EXIT_OK

    run_id = uuid.uuid4().hex
    symbols = load_tickers()
    result = extract_prices(source, symbols, trade_date)

    if result.prices.empty:
        print(f"No price data for {trade_date}", file=sys.stderr)
        return EXIT_FAILURE

    raw = add_metadata(
        result.prices,
        source_name=source.name,
        run_id=run_id,
        ingested_at=datetime.now(UTC),
    )
    path = partition_path(data_dir, trade_date)
    write_parquet_atomic(raw, path)

    print(f"Run ID: {run_id}")
    print(f"Trade date: {trade_date}")
    counts = result.prices["symbol"].value_counts()
    for symbol in symbols:
        if symbol in result.failed:
            print(f"  {symbol}: FAILED")
        else:
            print(f"  {symbol}: {counts.get(symbol, 0)} row(s)")
    print(f"Saved {len(raw)} row(s) to {path}")

    if result.failed:
        for symbol, reason in result.failed.items():
            print(f"Failed {symbol}: {reason}", file=sys.stderr)
        return EXIT_PARTIAL
    return EXIT_OK


def main(
    argv: list[str] | None = None,
    source: PriceSource | None = None,
    calendar: TradingCalendar | None = None,
) -> int:
    """Titik masuk CLI. Kembalikan exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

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
