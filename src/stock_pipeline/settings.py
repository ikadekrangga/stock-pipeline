"""Pengaturan koneksi database dari environment variable dan file .env."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from stock_pipeline.config import PROJECT_ROOT

DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"


class DatabaseSettings(BaseSettings):
    """Kredensial dan alamat PostgreSQL yang dipakai aplikasi.

    Dibaca dari environment variable berawalan DB_ (misalnya DB_PASSWORD),
    lalu dari file .env. Environment variable menang kalau keduanya ada.
    """

    model_config = SettingsConfigDict(
        env_prefix="DB_",
        env_file=DEFAULT_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "127.0.0.1"
    port: int = 5432
    name: str = "stocks"
    user: str
    password: SecretStr
    connect_timeout: int = 5
