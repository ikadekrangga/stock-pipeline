"""Menjalankan file SQL transform (staging dan mart) secara berurutan"""

from pathlib import Path

import psycopg

from stock_pipeline.config import PROJECT_ROOT

DEFAULT_TRANSFORM_DIR = PROJECT_ROOT / "sql" / "transform"


def list_transform_files(sql_dir: Path) -> list[Path]:
    """Kembalikan file .sql di sql_dir, urut nama (awalan nomor = urutan jalan)."""
    return sorted(sql_dir.glob("*.sql"))


def strip_psql_meta_commands(sql: str) -> str:
    """Membuang baris perintah khusus psql (diawali backslash)"""
    lines = sql.splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("\\"))


def apply_sql_file(conn: psycopg.Connection, path: Path) -> None:
    """Jalankan seluruh isi file SQL dalam satu transaksi."""
    sql = strip_psql_meta_commands(path.read_text(encoding="utf-8"))
    with conn.transaction():
        conn.execute(sql)
