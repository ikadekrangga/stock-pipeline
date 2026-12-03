"""Fixture bersama untuk semua test."""

import logging

import pytest
from tenacity import wait_none

from stock_pipeline.logging_config import HANDLER_NAME
from tests.fakes import FakeCalendar, FakeSource


@pytest.fixture(autouse=True)
def no_retry_wait(monkeypatch):
    """Matikan jeda retry di semua test supaya test tetap cepat."""
    monkeypatch.setattr("stock_pipeline.extract.RETRY_WAIT", wait_none())


@pytest.fixture(autouse=True)
def remove_json_handler():
    """Lepas handler JSON setelah setiap test supaya tidak bocor ke test lain."""
    yield
    root = logging.getLogger()
    for handler in list(root.handlers):
        if handler.get_name() == HANDLER_NAME:
            root.removeHandler(handler)


@pytest.fixture
def fake_source() -> FakeSource:
    """Sediakan FakeSource baru untuk setiap test."""
    return FakeSource()


@pytest.fixture
def fake_calendar() -> FakeCalendar:
    """Sediakan kalender palsu yang buka setiap hari."""
    return FakeCalendar()
