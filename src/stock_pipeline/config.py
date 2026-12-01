"""Load and validate configuration."""

import re
import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "tickers.toml"

TICKER_PATTERN = re.compile(r"[A-Z]{4}\.JK")


class TickersSection(BaseModel):
    """The [Tickers] Section of the config file."""

    model_config = ConfigDict(extra="forbid")

    symbols: list[str] = Field(min_length=1)

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, symbols: list[str]) -> list[str]:
        """Cek Format tiap symbol dan reject duplikat."""
        invalid = [s for s in symbols if not TICKER_PATTERN.fullmatch(s)]
        if invalid:
            raise ValueError(
                f"invalid ticker(s) {invalid}: expected format like 'BBCA.JK'"
            )

        duplicates = sorted({s for s in symbols if symbols.count(s) > 1})
        if duplicates:
            raise ValueError(f"duplicate ticker(S): {duplicates}")

        return symbols


class PipelineConfig(BaseModel):
    """Keseluruhan File Config"""

    model_config = ConfigDict(extra="forbid")
    tickers: TickersSection


def load_tickers(path: Path = DEFAULT_CONFIG_PATH) -> list[str]:
    """Read Config file dan Retir Validated List dari Ticker symbols"""
    with path.open("rb") as file:
        data = tomllib.load(file)

    config = PipelineConfig.model_validate(data)

    return config.tickers.symbols
