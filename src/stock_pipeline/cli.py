"""CLI interface pipeline saham."""

import argparse
import sys
from datetime import date, datetime
from importlib.metadata import version
from zoneinfo import ZoneInfo

from stock_pipeline.config import load_tickers
from stock_pipeline.extract import extract_prices
from stock_pipeline.sources import PriceSource, YFinanceSource

EXCHANGE_TZ = ZoneInfo("Asia/Jakarta")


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
    return parser


def run_extract(trade_date: date, source: PriceSource) -> int:
    """Jalankan extract untuk satu tanggal dan cetak ringkasannya."""
    symbols = load_tickers()
    prices = extract_prices(source, symbols, trade_date)

    if prices.empty:
        print(f"No price data for {trade_date}", file=sys.stderr)
        return 1

    print(f"Trade date: {trade_date}")
    counts = prices["symbol"].value_counts()
    for symbol in symbols:
        print(f"  {symbol}: {counts.get(symbol, 0)} row(s)")
    return 0


def main(argv: list[str] | None = None, source: PriceSource | None = None) -> int:
    """Titik masuk CLI. Kembalikan exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "extract":
        trade_date = args.date or today_in_jakarta()
        if source is None:
            source = YFinanceSource()
        return run_extract(trade_date, source)

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
