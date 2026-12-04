"""Test untuk DatabaseSettings."""

import pytest
from pydantic import ValidationError

from stock_pipeline.settings import DatabaseSettings

DB_VARS = ["DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"]


@pytest.fixture(autouse=True)
def clean_db_env(monkeypatch):
    """Pastikan environment variable DB_* milik mesin tidak ikut terbaca."""
    for name in DB_VARS:
        monkeypatch.delenv(name, raising=False)


def test_reads_values_from_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("DB_USER=app\nDB_PASSWORD=s3cret\nDB_PORT=5433\n")

    settings = DatabaseSettings(_env_file=env_file)

    assert settings.user == "app"
    assert settings.password.get_secret_value() == "s3cret"
    assert settings.port == 5433
    assert settings.host == "127.0.0.1"
    assert settings.name == "stocks"


def test_environment_variable_overrides_env_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("DB_USER=app\nDB_PASSWORD=from-file\n")
    monkeypatch.setenv("DB_PASSWORD", "from-env")

    settings = DatabaseSettings(_env_file=env_file)

    assert settings.password.get_secret_value() == "from-env"


def test_missing_password_is_rejected():
    with pytest.raises(ValidationError) as exc_info:
        DatabaseSettings(_env_file=None, user="app")

    fields = [err["loc"][0] for err in exc_info.value.errors()]
    assert fields == ["password"]


def test_password_is_hidden_when_printed():
    settings = DatabaseSettings(_env_file=None, user="app", password="s3cret")

    assert "s3cret" not in repr(settings)
    assert "s3cret" not in str(settings.model_dump())
