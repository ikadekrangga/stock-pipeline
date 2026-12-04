"""Test untuk pencatatan run (tanpa database)."""

import logging
from datetime import UTC, datetime

import psycopg

from stock_pipeline.runs import PostgresRunRecorder, RunContext
from stock_pipeline.settings import DatabaseSettings

SETTINGS = DatabaseSettings(_env_file=None, user="app", password="s3cret")
NOW = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)


def test_run_context_counts_rows():
    run = RunContext(run_id="abc")

    run.add_rows(5)
    run.add_rows(3)

    assert run.rows == 8


def test_recorder_failure_is_logged_once_and_then_disabled(monkeypatch, caplog):
    attempts = []

    def refuse(settings):
        attempts.append(settings)
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setattr("stock_pipeline.runs.connect", refuse)
    recorder = PostgresRunRecorder(SETTINGS)

    with caplog.at_level(logging.WARNING, logger="stock_pipeline.runs"):
        recorder.start("abc", "extract", {}, NOW)
        recorder.finish("abc", "success", 0, 5, None, NOW)

    assert len(attempts) == 1
    warnings = [r for r in caplog.records if r.getMessage() == "run_record_failed"]
    assert len(warnings) == 1
    assert warnings[0].error_type == "OperationalError"
