"""Test untuk structured JSON logging."""

import io
import json
import logging

from stock_pipeline.logging_config import configure_logging, run_id_var


def read_lines(stream: io.StringIO) -> list[dict]:
    """Ubah setiap baris output log menjadi dict."""
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_log_line_is_json_with_standard_and_extra_fields():
    stream = io.StringIO()
    configure_logging(stream=stream)

    logging.getLogger("test").info("symbol_fetched", extra={"symbol": "BBCA.JK"})

    [entry] = read_lines(stream)
    assert entry["level"] == "INFO"
    assert entry["logger"] == "test"
    assert entry["event"] == "symbol_fetched"
    assert entry["symbol"] == "BBCA.JK"
    assert entry["run_id"] is None
    assert entry["timestamp"].endswith("+00:00")


def test_run_id_from_context_is_attached():
    stream = io.StringIO()
    configure_logging(stream=stream)
    token = run_id_var.set("run-123")

    try:
        logging.getLogger("test").info("run_started")
    finally:
        run_id_var.reset(token)

    [entry] = read_lines(stream)
    assert entry["run_id"] == "run-123"


def test_exception_is_included():
    stream = io.StringIO()
    configure_logging(stream=stream)

    try:
        raise ValueError("boom")
    except ValueError:
        logging.getLogger("test").exception("run_crashed")

    [entry] = read_lines(stream)
    assert entry["level"] == "ERROR"
    assert "ValueError: boom" in entry["exception"]


def test_level_filters_lower_messages():
    stream = io.StringIO()
    configure_logging(level="WARNING", stream=stream)

    logging.getLogger("test").info("hidden")
    logging.getLogger("test").warning("shown")

    assert [entry["event"] for entry in read_lines(stream)] == ["shown"]


def test_configure_twice_keeps_single_handler():
    stream = io.StringIO()
    configure_logging(stream=io.StringIO())
    configure_logging(stream=stream)

    logging.getLogger("test").info("once")

    assert len(read_lines(stream)) == 1
