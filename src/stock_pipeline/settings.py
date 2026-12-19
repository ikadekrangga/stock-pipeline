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
    owner_user: str | None = None
    owner_password: SecretStr | None = None

    def as_owner(self) -> DatabaseSettings | None:
        """Salinan pengaturan dengan kredensial pemilik schema (untuk transform)

        Kembalikan None kalau DB_OWNER_USER atau DB_OWNER_PASSWORD masih belum diisi."""

        if self.owner_user is None or self.owner_password is None:
            return None

        return self.model_copy(
            update={"user": self.owner_user, "password": self.owner_password}
        )
