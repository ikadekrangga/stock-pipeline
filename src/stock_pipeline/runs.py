"""Pencatatan setiap run ke tabel market.pipeline_runs (audit log)."""

import json
import logging
import socket
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from typing import Protocol

import psycopg
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from stock_pipeline.db import connect
from stock_pipeline.settings import DatabaseSettings

logger = logging.getLogger(__name__)

STATUS_BY_EXIT_CODE = {0: "success", 1: "failed", 3: "partial"}
STATUS_CRASHED = "crashed"

START_SQL = """
    INSERT INTO market.pipeline_runs
        (run_id, command, status, params, hostname, started_at)
    VALUES (%s, %s, 'running', %s, %s, %s)
"""

FINISH_SQL = """
    UPDATE market.pipeline_runs
    SET status = %s, exit_code = %s, rows_written = %s, error = %s, finished_at = %s
    WHERE run_id = %s
"""


@dataclass
class RunContext:
    """Data milik satu run yang sedang berjalan."""

    run_id: str
    rows: int = 0

    def add_rows(self, count: int) -> None:
        """Tambahkan jumlah baris yang ditulis run ini."""
        self.rows += count


class RunRecorder(Protocol):
    """Kontrak pencatat run."""

    def start(
        self, run_id: str, command: str, params: dict, started_at: datetime
    ) -> None: ...

    def finish(
        self,
        run_id: str,
        status: str,
        exit_code: int | None,
        rows: int,
        error: str | None,
        finished_at: datetime,
    ) -> None: ...


class NullRunRecorder:
    """Pencatat yang tidak melakukan apa pun."""

    def start(self, run_id, command, params, started_at) -> None:
        pass

    def finish(self, run_id, status, exit_code, rows, error, finished_at) -> None:
        pass


class PostgresRunRecorder:
    """Catat run ke market.pipeline_runs. Best-effort: gagal tidak menghentikan run."""

    def __init__(self, settings: DatabaseSettings | None = None) -> None:
        self._settings = settings
        self._disabled = False

    def start(
        self, run_id: str, command: str, params: dict, started_at: datetime
    ) -> None:
        dumps = partial(json.dumps, default=str)
        self._execute(
            START_SQL,
            (run_id, command, Jsonb(params, dumps), socket.gethostname(), started_at),
        )

    def finish(
        self,
        run_id: str,
        status: str,
        exit_code: int | None,
        rows: int,
        error: str | None,
        finished_at: datetime,
    ) -> None:
        self._execute(FINISH_SQL, (status, exit_code, rows, error, finished_at, run_id))

    def _execute(self, sql: str, params: tuple) -> None:
        """Jalankan satu perintah di koneksi sendiri; kalau gagal, matikan pencatat."""
        if self._disabled:
            return
        try:
            if self._settings is None:
                self._settings = DatabaseSettings()
            with connect(self._settings) as conn:
                conn.execute(sql, params)
        except ValidationError:
            self._disable("ValidationError", "database settings are invalid")
        except psycopg.Error as exc:
            self._disable(type(exc).__name__, str(exc))

    def _disable(self, error_type: str, error: str) -> None:
        self._disabled = True
        logger.warning(
            "run_record_failed", extra={"error_type": error_type, "error": error}
        )
