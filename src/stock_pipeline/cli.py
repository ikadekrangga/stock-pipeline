"CLI interface pipeline saham"

import argparse
import sys
from importlib.metadata import version


def main(argv: list[str] | None = None) -> int:
    """Parsing Command line argument dan menjalankan command input"""
    parser = argparse.ArgumentParser(
        prog="stock-pipeline",
        description="Ekstraksi IDX daily harga saham dan memasukkan ke PostgreSQL.",
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('stock_pipeline')}",
    )

    parser.parse_args(argv)

    return 0


if __name__ == "__main__":
    sys.exit(main())
