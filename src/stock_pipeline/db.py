"""Koneksi ke PostgreSQL"""

import psycopg

from stock_pipeline.settings import DatabaseSettings

APPLICATION_NAME = "stock-pipeline"


def connect(settings: DatabaseSettings) -> psycopg.Connection:
    """Buka koneksi baru ke PostgreSQL memakai pengaturan yang diberikan.

    Koneksi memakai autocommit: setiap transaksi dibuka secara eksplisit
    dengan `with conn.transaction():`.
    """
    return psycopg.connect(
        host=settings.host,
        port=settings.port,
        dbname=settings.name,
        user=settings.user,
        password=settings.password.get_secret_value(),
        connect_timeout=settings.connect_timeout,
        application_name=APPLICATION_NAME,
        autocommit=True,
    )


def check_connection(settings: DatabaseSettings) -> dict[str, str]:
    """Menghubungkan ke database lalu return user dan version server."""
    with connect(settings) as conn:
        current_user, server_version = conn.execute(
            "SELECT current_user,   current_setting('server_version')"
        ).fetchone()
    return {"current user": current_user, "server version": server_version}
